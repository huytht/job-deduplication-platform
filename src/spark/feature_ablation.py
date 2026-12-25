"""Paired 10-vs-9 feature experiment using the frozen original base IDs/folds.

Historical research collections and artifacts are read-only. The RF is the only
model used for real-pair triage, consistent with the original experiment.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random
from time import perf_counter

from pyspark.ml.classification import LogisticRegression, RandomForestClassifier, GBTClassifier
from pyspark.ml.feature import VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F, Window, types as T

import ml_triage_and_graph_resolution as original
from perturbation_eval import _build_synthetic_rows, _apply_layer1, SYNTH_SCHEMA, _is_base_eligible, _supports_req_exp_years
from benchmark import SCHEMA, SEED, disk
from spark_mongo_utils import start_spark, read_mongo
from canonical_mapping_sql import write_json, export_csv


def save_csv(path, rows):
    assert rows and not path.exists()
    with path.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def decision(df):
    return df.withColumn('p_dup',vector_to_array('probability')[1]).withColumn('ml_decision',F.when((F.col('p_dup')>=.85)&(F.col('has_unresolved_exp')<.5),'auto_merge').when(F.col('p_dup')<=.20,'auto_keep_separate').otherwise('borderline_exception'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--sample-only',action='store_true');a=p.parse_args()
    if not a.sample_only:
        a.root.mkdir(parents=True,exist_ok=False);(a.root/'sql').mkdir()
    else:
        assert json.loads((a.root/'training_verification.json').read_text())['status']=='PASS'
    spark=start_spark('Tinix-Feature-Ablation-Locked-Groups')
    spark.sparkContext.setCheckpointDir(str(a.root/'checkpoints'))
    try:
        jobs=read_mongo(spark,'jobs_clean',SCHEMA)
        if a.sample_only:
            outputs={n:spark.read.parquet(str(a.root/f'real_triage_{n}.parquet')) for n in [10,9]}
            with (a.root/'real_triage_counts.csv').open() as f:
                counts=[{**r,'n_features':int(r['n_features']),'count':int(r['count'])} for r in csv.DictReader(f)]
            sample_pairs(spark,a.root,jobs,outputs,counts)
            return
        eligible=jobs.where((F.col('job_industry')=='IT phần mềm')&(F.col('id')==F.col('exact_canonical_id'))).select('id','company_key','year','title_key','job_description','requirements','location_norm','experience_norm').orderBy('id').collect()
        general=[r for r in eligible if _is_base_eligible(r)]
        full=[r for r in general if _supports_req_exp_years(r)]
        rng=random.Random(SEED)
        selected=rng.sample(full,200) if len(full)>=200 else full+rng.sample([r for r in general if r.id not in {x.id for x in full}],200-len(full))
        selected.sort(key=lambda r:int(r.id));base_ids=[int(r.id) for r in selected]
        with open('outputs/benchmarks/perturbation_pairs.csv',newline='',encoding='utf8') as f: historical=list(csv.DictReader(f))
        assert base_ids==sorted({int(r['base_job_id']) for r in historical}), 'Base IDs drifted.'
        shuffled=list(base_ids);random.Random(SEED).shuffle(shuffled);fold_map={bid:i%5 for i,bid in enumerate(shuffled)}
        save_csv(a.root/'locked_fold_map.csv',[{'base_job_id':i,'fold':fold_map[i]} for i in base_ids])
        synth_rows,specs=_build_synthetic_rows(selected)
        assert {(r['base_job_id'],r['scenario'],r['base_syn_id'],r['variant_syn_id']) for r in specs}=={(int(r['base_job_id']),r['scenario'],int(r['base_syn_id']),int(r['variant_syn_id'])) for r in historical}
        synth=disk(_apply_layer1(spark.createDataFrame(synth_rows,SYNTH_SCHEMA)))
        hashes={r.id:r.exact_hash for r in synth.select('id','exact_hash').collect()}
        assert all(hashes[int(r['base_syn_id'])]==r['orig_exact_hash'] and hashes[int(r['variant_syn_id'])]==r['variant_exact_hash'] for r in historical)
        nodes=disk(original._prepare_node_features(synth))
        pair_schema='id_low long, id_high long, base_job_id long, fold int, scenario string, gold_label string, label double'
        pairs=spark.createDataFrame([(r['base_syn_id'],r['variant_syn_id'],r['base_job_id'],fold_map[r['base_job_id']],r['scenario'],r['gold_label'],float(r['gold_label']=='duplicate')) for r in specs],pair_schema)
        feat=disk(original._extract_pair_features(pairs,nodes))
        feat.write.mode('errorifexists').parquet(str(a.root/'synthetic_features.parquet'))
        specs_model=[('logistic_regression',lambda:LogisticRegression(maxIter=50,regParam=.05,featuresCol='features',labelCol='label')),('random_forest',lambda:RandomForestClassifier(numTrees=100,maxDepth=6,seed=SEED,featuresCol='features',labelCol='label')),('gbt_classifier',lambda:GBTClassifier(maxIter=40,maxDepth=5,seed=SEED,featuresCol='features',labelCol='label'))]
        summaries=[];folds=[];oof=[];s7rows=[];rf={}
        for n in [10,9]:
            cols=original.FEATURE_COLS if n==10 else original.FEATURE_COLS[:-1]
            framed=disk(VectorAssembler(inputCols=cols,outputCol='features',handleInvalid='keep').transform(feat))
            binary=framed.where(F.col('gold_label').isin('duplicate','distinct')).cache();ambiguous=framed.where("gold_label = 'uncertain'").cache()
            assert binary.count()==1200 and ambiguous.count()==200
            for key,builder in specs_model:
                pooled=[];t=perf_counter()
                for fold in range(5):
                    train=binary.where(F.col('fold')!=fold);val=binary.where(F.col('fold')==fold)
                    assert train.select('base_job_id').distinct().join(val.select('base_job_id').distinct(),'base_job_id').count()==0
                    model=builder().fit(train)
                    pred=model.transform(val).withColumn('p_dup',vector_to_array('probability')[1]).select('id_low','id_high','base_job_id','fold','scenario','label','prediction','p_dup').collect()
                    rows=[r.asDict() for r in pred];pooled+=rows
                    metrics=original._classification_metrics([int(r['label']) for r in rows],[int(r['prediction']) for r in rows],[r['p_dup'] for r in rows])
                    folds.append({'n_features':n,'model':key,'fold':fold,'n':len(rows),**metrics})
                    oof += [{'n_features':n,'model':key,**r} for r in rows]
                cvtime=perf_counter()-t
                fullmodel=builder().fit(binary)
                if key=='random_forest':
                    rf[n]=fullmodel;fullmodel.write().save(str(a.root/f'rf_{n}_model'))
                s7=decision(fullmodel.transform(ambiguous)).select('base_job_id','ml_decision','p_dup').collect()
                s7rows += [{'n_features':n,'model':key,**r.asDict()} for r in s7]
                count={d:sum(r.ml_decision==d for r in s7) for d in ['auto_merge','borderline_exception','auto_keep_separate']}
                metrics=original._classification_metrics([int(r['label']) for r in pooled],[int(r['prediction']) for r in pooled],[r['p_dup'] for r in pooled])
                summaries.append({'n_features':n,'model':key,'n':len(pooled),**metrics,'cv_seconds':cvtime,**{'s7_'+k:v for k,v in count.items()}})
                print('CV_RESULT '+json.dumps(summaries[-1]),flush=True)
            binary.unpersist();ambiguous.unpersist()
        save_csv(a.root/'cv_comparison.csv',summaries);save_csv(a.root/'cv_by_fold.csv',folds);save_csv(a.root/'oof_predictions.csv',oof);save_csv(a.root/'s7_predictions.csv',s7rows)
        write_json(a.root/'training_verification.json',{'status':'PASS','bases':200,'pairs':1400,'binary':1200,'s7':200,'seed':SEED,'base_ids_and_synthetic_hashes_match_historical':True,'fold_rule':'Random(42).shuffle(sorted(base_ids)); index % 5','features':original.FEATURE_COLS,'ablated_feature':'exact_hash_match','hyperparameters':{'LR':{'maxIter':50,'regParam':.05},'RF':{'numTrees':100,'maxDepth':6,'seed':42},'GBT':{'maxIter':40,'maxDepth':5,'seed':42}}})
        real=spark.read.parquet('outputs/benchmarks/pair_results/n606878/after_attributes').select('id_low','id_high','status')
        ids=real.select(F.col('id_low').alias('id')).union(real.select(F.col('id_high').alias('id'))).distinct()
        realnodes=disk(original._prepare_node_features(jobs.join(ids,'id')))
        realfeat=disk(original._extract_pair_features(real,realnodes))
        assert realfeat.count()==1113112 and realfeat.where('exact_hash_match != 0').count()==0
        realfeat.write.mode('errorifexists').parquet(str(a.root/'real_features.parquet'))
        outputs={};counts=[]
        for n in [10,9]:
            cols=original.FEATURE_COLS if n==10 else original.FEATURE_COLS[:-1]
            vec=VectorAssembler(inputCols=cols,outputCol='features',handleInvalid='keep').transform(realfeat)
            pred=decision(rf[n].transform(vec)).select('id_low','id_high','status','ml_decision','p_dup')
            pred.write.mode('errorifexists').parquet(str(a.root/f'real_triage_{n}.parquet'))
            outputs[n]=spark.read.parquet(str(a.root/f'real_triage_{n}.parquet'))
            counts += [{'n_features':n,**r.asDict()} for r in outputs[n].groupBy('status','ml_decision').count().collect()]
        save_csv(a.root/'real_triage_counts.csv',counts)
        trans=outputs[10].select('id_low','id_high','status',F.col('ml_decision').alias('decision_10')).join(outputs[9].select('id_low','id_high',F.col('ml_decision').alias('decision_9')),['id_low','id_high'])
        save_csv(a.root/'real_decision_transitions.csv',[r.asDict() for r in trans.groupBy('status','decision_10','decision_9').count().orderBy('status','decision_10','decision_9').collect()])
        sample_pairs(spark,a.root,jobs,outputs,counts)
    finally: spark.stop()


def sample_pairs(spark,root,jobs,outputs,counts):
    from types import SimpleNamespace
    a=SimpleNamespace(root=root)
    trans=outputs[10].select('id_low','id_high','status',F.col('ml_decision').alias('decision_10')).join(outputs[9].select('id_low','id_high',F.col('ml_decision').alias('decision_9')),['id_low','id_high'])
    # Sampling uses the explicit frozen ten-feature rerun, never hidden labels.
    strata=outputs[10].withColumn('stratum',F.when(F.col('status')=='review_needed','review_needed').otherwise(F.concat(F.lit('high/'),F.col('ml_decision'))))
    allocation={'high/auto_merge':70,'high/borderline_exception':50,'high/auto_keep_separate':30,'review_needed':50}
    ns={r.stratum:r['count'] for r in strata.groupBy('stratum').count().collect()}
    assert set(ns)==set(allocation) and all(ns[h]>=allocation[h] for h in ns)
    meta=[{'stratum':h,'N_h':ns[h],'n_h':allocation[h],'w_h':ns[h]/allocation[h],'population_share':ns[h]/1113112} for h in allocation]
    metadata=spark.createDataFrame([{'stratum':m['stratum'],'population_n':m['N_h'],'sample_n':m['n_h'],'design_weight':m['w_h'],'population_share':m['population_share']} for m in meta])
    ranked=strata.withColumn('_random',F.sha2(F.concat_ws(':',F.lit(str(SEED)),F.col('id_low'),F.col('id_high')),256)).withColumn('_rank',F.row_number().over(Window.partitionBy('stratum').orderBy('_random','id_low','id_high'))).join(metadata,'stratum').where(F.col('_rank')<=F.col('sample_n'))
    sampled=ranked.withColumn('pair_id',F.concat(F.lit('ITX-'),F.substring(F.sha2(F.concat_ws(':',F.col('id_low'),F.col('id_high')),256),1,16)))
    assert sampled.count()==200 and sampled.select('pair_id').distinct().count()==200
    cols=['id','company_key','year','job_industry','location_norm','experience_norm','job_description','requirements']
    # Raw titles/salaries are presentation context, not sampling variables.
    raw_schema=T.StructType(list(original.RAW_EXTRA_SCHEMA.fields)+[T.StructField('company_name',T.StringType(),True)])
    raw=read_mongo(spark,'jobs_raw',raw_schema).select('id','job_title','salary','company_name')
    context=jobs.select(*cols).join(raw,'id')
    joined=sampled
    for side,ident in [('low','id_low'),('high','id_high')]:
        c=context.select(F.col('id').alias(ident),*[F.col(c).alias(f'{c}_{side}') for c in context.columns if c!='id'])
        joined=joined.join(c,ident)
    sample_meta=joined.select('pair_id','id_low','id_high','stratum','population_n','sample_n','design_weight','population_share','p_dup','status','ml_decision',F.col('company_key_low').alias('company_key')).orderBy('pair_id').collect()
    evaldir=Path('outputs/eval');evaldir.mkdir(exist_ok=True)
    metadata_rows=[]
    for r in sample_meta:
        d=r.asDict();d['N_h']=d.pop('population_n');d['n_h']=d.pop('sample_n');d['w_h']=d.pop('design_weight');metadata_rows.append(d)
    save_csv(evaldir/'pairs_to_label_metadata.csv',metadata_rows)
    write_json(evaldir/'pairs_to_label_design.json',{'population_run':a.root.name,'population':'ten-feature RF rerun; all real candidate pairs, not IT-only','N':1113112,'n':200,'seed':SEED,'strata':meta,'sampling':'fixed-seed SHA-256 uniform-order without replacement within each stratum','weights':'N_h/n_h','labels':'blank; no human labels invented','baseline_source':'historical base IDs + original fold rule; per-pair historical RF predictions were not persisted'})
    fields=['pair_id','id_low','id_high']+[c for c in joined.columns if c.endswith('_low') or c.endswith('_high')]
    fields=list(dict.fromkeys(fields))
    blind=joined.select(*fields).withColumn('label',F.lit('')).withColumn('note',F.lit('')).orderBy(F.sha2(F.concat(F.lit('blind-42'),F.col('pair_id')),256)).collect()
    save_csv(evaldir/'pairs_to_label_blind.csv',[r.asDict() for r in blind])
    # Compare aggregate reproducibility with the historical ten-feature RF.
    with open('outputs/benchmarks/stage3_ml_triage_real.csv',newline='') as f: oldcounts={(r['rule_status'],r['ml_decision']):int(r['pair_count']) for r in csv.DictReader(f)}
    current={(r['status'],r['ml_decision']):r['count'] for r in counts if r['n_features']==10}
    write_json(a.root/'verification.json',{'status':'PASS','real_pairs':1113112,'real_exact_hash_nonzero':0,'training_split_locked':True,'historical_triage_counts_match':oldcounts==current,'historical_counts':{str(k):v for k,v in oldcounts.items()},'rerun_counts':{str(k):v for k,v in current.items()},'n_changed_decision':trans.where('decision_10 != decision_9').count(),'sample_size':200,'strata':meta,'sample_has_no_labels':all(r.label=='' for r in blind)})
    print('ABLATION_AND_BLIND_SAMPLE_PASS',flush=True)


if __name__=='__main__':main()
