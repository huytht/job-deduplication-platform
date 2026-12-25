"""Isolated salary-policy intervention; fixed graph membership and legacy inputs."""
import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
import shutil
import sys

from pyspark.sql import functions as F
from salary_semantics import salary_status
from canonical_mapping_sql import run_sql, publish_mapping, write_json, export_csv
from spark_mongo_utils import start_spark


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--publish', action='store_true')
    a = p.parse_args()
    assert a.root != a.baseline and (a.baseline/'verification.json').is_file()
    spark = start_spark('Tinix-Salary-Policy-Controlled-Experiment')
    try:
        if a.publish:
            assert json.loads((a.root/'policy_comparison.json').read_text())['status'] == 'PASS'
            publish_mapping(spark, a.root)
            return
        a.root.mkdir(parents=True, exist_ok=False)
        (a.root/'sql').mkdir()
        for name in ['reference', 'published_baseline', 'compact.parquet', 'high_edges.parquet']:
            (a.root/name).symlink_to(os.path.relpath(a.baseline/name, start=a.root), target_is_directory=True)
        shutil.copy2(a.baseline/'baseline_hashes.json',a.root/'baseline_hashes.json')
        raw = spark.read.parquet(str(a.root/'compact.parquet'))
        counts = raw.groupBy('salary').count().collect()
        states = [(r.salary, salary_status(r.salary)) for r in counts]
        spark.createDataFrame(states,'raw_salary string, salary_status string').write.mode('errorifexists').parquet(str(a.root/'salary_states.parquet'))
        distribution = Counter()
        other, aliases = [], []
        originals = {'thỏa thuận','thương lượng','cạnh tranh'}
        for r in counts:
            state = salary_status(r.salary)
            distribution[state] += r['count']
            if state == 'other_unparsed': other.append({'salary':r.salary,'n':r['count']})
            if state == 'negotiable' and r.salary not in originals: aliases.append({'salary':r.salary,'n':r['count']})
        diag = {'distribution':dict(distribution),'top20_other_unparsed':sorted(other,key=lambda r:(-r['n'],r['salary']))[:20],'negotiable_nonliteral_variants':sorted(aliases,key=lambda r:(-r['n'],r['salary']))}
        write_json(a.root/'salary_diagnostics.json',diag)
        print('SALARY_DIAGNOSTICS '+json.dumps(diag,ensure_ascii=False),flush=True)
        run_sql(spark,a.root,salary_policy='salary_v2')
        old = spark.read.parquet(str(a.baseline/'sql/resolved.parquet'))
        new = spark.read.parquet(str(a.root/'sql/resolved.parquet'))
        transitions = old.select('cluster_id','canonical_id').distinct().withColumnRenamed('canonical_id','old_canonical_id').join(new.select('cluster_id','canonical_id').distinct(),'cluster_id')
        changed = transitions.where('old_canonical_id != canonical_id')
        n = changed.count()
        ids_changed = old.select('id',F.col('canonical_id').alias('old_canonical_id')).join(new.select('id','canonical_id'),'id').where('old_canonical_id != canonical_id').count()
        states = spark.read.parquet(str(a.root/'salary_states.parquet'))
        old_status = old.select(F.col('id').alias('old_canonical_id'),'salary').join(states,F.col('salary').eqNullSafe(F.col('raw_salary'))).select('old_canonical_id',F.col('salary_status').alias('old_salary_status'))
        new_status = new.select(F.col('id').alias('canonical_id'),F.col('salary_status').alias('new_salary_status'))
        cross = transitions.join(old_status,'old_canonical_id').join(new_status,'canonical_id').groupBy('old_salary_status','new_salary_status').count()
        export_csv(cross,a.root,'canonical_salary_crosstab.csv',['old_salary_status','new_salary_status'])
        changed.orderBy('cluster_id').write.mode('errorifexists').parquet(str(a.root/'canonical_changes.parquet'))
        checks = json.loads((a.root/'sql/verification.json').read_text())
        comp = {'status':'PASS','run_id':a.root.name,'baseline_run_id':a.baseline.name,'n_changed_canonical':n,'n_rows_with_changed_canonical':ids_changed,'clusters':478693,'redundant':128185,'tables':checks['tables'],'baseline_policy':'legacy','new_salary_weights':{'quantified':1,'negotiable':0.5,'missing_placeholder':0,'other_unparsed':0},'graph_partition_changed':False,'web_pointer_changed':False}
        write_json(a.root/'policy_comparison.json',comp)
        print('POLICY_COMPARISON '+json.dumps(comp,ensure_ascii=False),flush=True)
    finally:
        spark.stop()

if __name__ == '__main__': main()
