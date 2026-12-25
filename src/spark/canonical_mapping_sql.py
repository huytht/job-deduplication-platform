"""Isolated legacy-to-Spark-SQL migration of canonical selection and aggregates.

Union-Find stays on the driver. Historical collections/CSV files are read only.
The legacy reference is IO-adapted from a locked source file, never published.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import inspect
import json
import os
from collections import Counter
from pathlib import Path
from time import perf_counter

from pymongo import MongoClient
from pyspark.sql import functions as F, types as T, Window

import ml_triage_and_graph_resolution as legacy
from benchmark import SCHEMA
from spark_mongo_utils import read_mongo, start_spark, save_mongo

ROWS = 606878
TABLES = (
    "stage3_graph_sensitivity.csv", "stage3_graph_cluster_sizes.csv",
    "stage3_before_after_macro.csv", "stage3_company_profiles.csv", "stage3_glm_dataset.csv",
)
# Python str.strip whitespace, also including the ASCII information separators.
WS = r"[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]"


def write_json(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def write_csv(path, columns, rows):
    with path.open('w', encoding='utf8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)


def has_legacy_text(column):
    text = F.lower(F.regexp_replace(column.cast('string'), '^' + WS + '+|' + WS + '+$', ''))
    return F.coalesce((F.length(text) > 0) & ~text.isin('none', 'null', 'n/a', 'chưa cập nhật', 'không'), F.lit(False))


def fallback(column, default='(không rõ)'):
    return F.when(F.length(column) > 0, column).otherwise(F.lit(default))


def snapshot(spark, root):
    clean = read_mongo(spark, 'jobs_clean', SCHEMA)
    raw = read_mongo(spark, 'jobs_raw', legacy.RAW_EXTRA_SCHEMA)
    compact = clean.select(
        'id', 'year', 'exact_canonical_id', 'company_key', 'job_industry',
        'location_norm', 'experience_norm',
        F.array_contains('quality_flags', 'company_missing').alias('q_missing'),
        F.array_contains('quality_flags', 'company_placeholder').alias('q_placeholder'),
        F.array_contains('quality_flags', 'agency_name_hint').alias('q_agency'),
        F.array_contains('quality_flags', 'requirements_missing').alias('q_req_miss'),
        F.length(F.coalesce('job_description', F.lit(''))).alias('desc_len'),
        F.length(F.coalesce('requirements', F.lit(''))).alias('req_len'),
    ).join(raw.select('id', 'job_title', 'salary', 'benefits', 'education_level'), 'id', 'left')
    compact = compact.withColumn('legacy_ordinal', F.monotonically_increasing_id())
    compact.write.mode('errorifexists').parquet(str(root / 'compact.parquet'))
    frozen = spark.read.parquet(str(root / 'compact.parquet'))
    assert frozen.count() == ROWS and frozen.select('id').distinct().count() == ROWS
    edges = spark.read.parquet(str(legacy.OUT / 'pair_results/n606878/after_attributes'))
    edges.where('passes_attributes').select('id_low', 'id_high', 'jaccard').write.mode('errorifexists').parquet(str(root / 'high_edges.parquet'))
    print('SNAPSHOT_READY rows=606878', flush=True)
    return frozen


def capture_reference(spark, root, compact):
    """Adapt only output sinks and compact input, keeping the legacy algorithm."""
    source = (root / 'stage3_locked.py').read_text()
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'run_module_3b_graph_and_macro')
    edited = {'raw_input': 0, 'compact_input': 0, 'mongo_sink': 0}
    body = []
    for statement in node.body:
        if isinstance(statement, ast.Assign) and any(isinstance(x, ast.Name) and x.id == 'jobs_raw_extra' for x in statement.targets):
            statement.value = ast.Constant(None); edited['raw_input'] += 1
        elif isinstance(statement, ast.Assign) and any(isinstance(x, ast.Name) and x.id == 'joined_compact' for x in statement.targets):
            statement.value = ast.Name(id='_frozen_compact', ctx=ast.Load()); edited['compact_input'] += 1
        elif isinstance(statement, ast.With) and any(isinstance(x.context_expr, ast.Call) and isinstance(x.context_expr.func, ast.Name) and x.context_expr.func.id == 'MongoClient' for x in statement.items):
            edited['mongo_sink'] += 1
            continue
        body.append(statement)
    assert edited == {'raw_input': 1, 'compact_input': 1, 'mongo_sink': 1}
    body.append(ast.parse('return {"mapping": job_to_final_canonical, "records": records, "components": guarded_comps}').body[0])
    node.body = body
    tree = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    adapted = ast.unparse(tree)
    (root / 'reference/legacy_io_adapter.py').write_text(adapted + '\n')
    def sink(path, columns, rows):
        assert path.parent == legacy.OUT and path.name in TABLES
        write_csv(root / 'reference' / path.name, columns, rows)
    namespace = dict(legacy.__dict__)
    namespace.update(write_csv=sink, _frozen_compact=compact.orderBy('legacy_ordinal'))
    exec(compile(tree, '<locked-legacy-io-adapter>', 'exec'), namespace)
    result = namespace['run_module_3b_graph_and_macro'](spark, None)
    records, mapping, components = result['records'], result['mapping'], result['components']
    membership = {}
    graph_rows = []
    for nodes, edges, guarded in components:
        key = 'G:' + str(min(nodes))
        for node_id in nodes:
            membership[node_id] = (key, len(nodes))
            graph_rows.append((node_id, key, len(nodes)))
    write_csv(root / 'reference/graph_membership.csv', ['exact_rep', 'graph_cluster_id', 'graph_rep_count'], sorted(graph_rows))
    sizes = Counter(mapping.values())
    def rows():
        for jid in sorted(records):
            exact = records[jid][2]
            graph = membership.get(exact)
            key = graph[0] if graph else 'E:' + str(exact)
            typ = ('graph_and_exact' if sizes[mapping[jid]] > graph[1] else 'graph_near') if graph else ('exact_only' if sizes[mapping[jid]] > 1 else 'singleton')
            yield jid, mapping[jid], exact, key, typ, records[jid][14]
    write_csv(root / 'reference/canonical_mapping.csv', ['id', 'canonical_id', 'exact_canonical_id', 'cluster_id', 'cluster_type', 'completeness_score'], rows())
    write_json(root / 'reference/receipt.json', {'rows': len(records), 'canonical_count': len(sizes), 'redundant': len(records)-len(sizes), 'io_adaptations': edited, 'algorithm_source_sha256': hashlib.sha256(source.encode()).hexdigest(), 'legacy_algorithm_not_published': True})
    print(f'REFERENCE_READY rows={len(records)} canonicals={len(sizes)}', flush=True)


def export_csv(frame, root, name, order):
    target = root / 'sql' / name
    folder = root / 'sql' / (name + '.parts')
    frame.orderBy(*order).coalesce(1).write.mode('errorifexists').option('header', True).option('escape', '"').option('ignoreLeadingWhiteSpace', False).option('ignoreTrailingWhiteSpace', False).csv(str(folder))
    part = next(folder.glob('part-*.csv'))
    part.replace(target)
    import shutil
    shutil.rmtree(folder)


def csv_frame(spark, path, schema):
    return spark.read.schema(schema).option('header', True).option('multiLine', True).option('escape', '"').csv(str(path))


def compare_frames(left, right):
    a = left.exceptAll(right)
    b = right.exceptAll(left)
    n_a, n_b = a.count(), b.count()
    return {'left_only': n_a, 'right_only': n_b,
            'left_sample': [r.asDict() for r in a.limit(4).collect()] if n_a else [],
            'right_sample': [r.asDict() for r in b.limit(4).collect()] if n_b else []}


def run_sql(spark, root, resume=False, salary_policy="legacy"):
    from pyspark import StorageLevel
    assert (root / 'reference/receipt.json').is_file()
    if not resume:
        assert not (root / 'sql/canonical_mapping.parquet').exists()
    else:
        assert (root / 'sql/resolved.parquet').is_dir()
    start = perf_counter()
    if not resume:
        raw = spark.read.parquet(str(root / 'compact.parquet'))
        salary_points = has_legacy_text(F.col('salary')).cast('double')
        if salary_policy == 'salary_v2':
            states = spark.read.parquet(str(root / 'salary_states.parquet'))
            raw = raw.join(F.broadcast(states), raw.salary.eqNullSafe(states.raw_salary), 'left').drop('raw_salary')
            assert raw.where(F.col('salary_status').isNull()).count() == 0
            salary_points = F.when(F.col('salary_status') == 'quantified', 1.0).when(F.col('salary_status') == 'negotiable', 0.5).otherwise(0.0)
        score = (
            salary_points
            + (~F.coalesce(F.col('q_req_miss'), F.lit(False))).cast('double')
            + has_legacy_text(F.col('benefits')).cast('double')
            + has_legacy_text(F.col('education_level')).cast('double')
            + (F.coalesce(F.length('location_norm'), F.lit(0)) > 0).cast('double')
            + (F.coalesce(F.length('experience_norm'), F.lit(0)) > 0).__and__(F.coalesce(F.col('experience_norm') != 'unresolved', F.lit(False))).cast('double')
            + F.lit(0.001) * F.least(F.lit(500), F.col('desc_len') + F.col('req_len'))
        )
        graph_schema = 'exact_rep long, graph_cluster_id string, graph_rep_count long'
        graph = spark.read.schema(graph_schema).option('header', True).csv(str(root / 'reference/graph_membership.csv'))
        base = raw.withColumn('completeness_score', score).join(graph, raw.exact_canonical_id == graph.exact_rep, 'left').drop('exact_rep')
        base = base.withColumn('cluster_id', F.coalesce('graph_cluster_id', F.concat(F.lit('E:'), F.col('exact_canonical_id'))))
        sizes = base.groupBy('cluster_id').agg(F.count('*').alias('cluster_size'), F.max('graph_rep_count').alias('graph_rep_count_for_cluster'))
        chosen = base.withColumn('_rank', F.row_number().over(Window.partitionBy('cluster_id').orderBy(F.desc('completeness_score'), F.asc('id')))).where('_rank = 1').select('cluster_id', F.col('id').alias('canonical_id'))
        resolved = base.join(chosen, 'cluster_id').join(sizes, 'cluster_id')
        typ = F.when(F.col('graph_cluster_id').isNotNull(), F.when(F.col('cluster_size') > F.col('graph_rep_count_for_cluster'), 'graph_and_exact').otherwise('graph_near')).otherwise(F.when(F.col('cluster_size') > 1, 'exact_only').otherwise('singleton'))
        resolved = resolved.withColumn('cluster_type', typ).withColumn('industry', fallback(F.col('job_industry'))).withColumn('loc', fallback(F.col('location_norm'))).withColumn('exp', fallback(F.col('experience_norm'))).withColumn('year', F.coalesce('year', F.lit(0)))
        bad_company = F.col('company_key').isNull() | (F.length('company_key') == 0) | F.coalesce('q_missing', F.lit(False)) | F.coalesce('q_placeholder', F.lit(False))
        resolved = resolved.withColumn('bootstrap_company', F.when(bad_company, F.concat(F.lit('unknown-row:'), F.col('id'))).otherwise(F.col('company_key')))
        resolved = resolved.withColumn('is_exact_rep', (F.col('id') == F.col('exact_canonical_id')).cast('int')).withColumn('is_auto_rep', (F.col('id') == F.col('canonical_id')).cast('int')).withColumn('has_salary', has_legacy_text(F.col('salary')).cast('int'))
        resolved = resolved.withColumn('is_agency', F.coalesce('q_agency', F.lit(False)).cast('int')).withColumn('is_unresolved_exp', (F.col('exp') == 'unresolved').cast('int')).withColumn('has_req', (~F.coalesce('q_req_miss', F.lit(False))).cast('int'))
        resolved.write.mode('errorifexists').parquet(str(root / 'sql/resolved.parquet'))
    rows = spark.read.parquet(str(root / 'sql/resolved.parquet')).persist(StorageLevel.DISK_ONLY)
    assert rows.count() == ROWS
    print('SQL_RESOLVED_READY', flush=True)
    mapping = rows.select('id', 'canonical_id', 'exact_canonical_id', 'cluster_id', 'cluster_type', 'completeness_score')
    reference = csv_frame(spark, root / 'reference/canonical_mapping.csv', mapping.schema)
    mapping_diff = compare_frames(mapping, reference)
    if salary_policy == 'legacy':
        assert mapping_diff['left_only'] == mapping_diff['right_only'] == 0, mapping_diff
    else:
        stable_columns = ['id', 'exact_canonical_id', 'cluster_id', 'cluster_type']
        stable_diff = compare_frames(mapping.select(*stable_columns), reference.select(*stable_columns))
        assert stable_diff['left_only'] == stable_diff['right_only'] == 0, stable_diff
    unique = mapping.select('id').distinct().count()
    canonicals = mapping.select('canonical_id').distinct().count()
    clusters = mapping.select('cluster_id').distinct().count()
    assert unique == ROWS and canonicals == clusters == 478693
    targets = mapping.select(F.col('id').alias('target_id'), F.col('canonical_id').alias('target_canonical'), F.col('cluster_id').alias('target_cluster'))
    invalid = mapping.join(targets, mapping.canonical_id == targets.target_id, 'left').where(F.col('target_id').isNull() | (F.col('target_id') != F.col('target_canonical')) | (F.col('cluster_id') != F.col('target_cluster'))).count()
    assert invalid == 0
    run_id = root.name
    public_mapping = mapping.withColumn('run_id', F.lit(run_id)).withColumn('_id', F.concat(F.lit(run_id + ':'), F.col('id')))
    if not resume:
        public_mapping.write.mode('errorifexists').parquet(str(root / 'sql/canonical_mapping.parquet'))
    else:
        saved = spark.read.parquet(str(root / 'sql/canonical_mapping.parquet'))
        saved_diff = compare_frames(saved.select(*mapping.columns), mapping)
        assert saved_diff['left_only'] == saved_diff['right_only'] == 0
    print('SQL_MAPPING_VALIDATED policy=' + salary_policy + ' rows=606878 canonical_count=478693', flush=True)
    dims = [('year', F.col('year').cast('string')), ('industry', F.col('industry')), ('location', F.col('loc')), ('experience_norm', F.col('exp')), ('salary_disclosed', F.when(F.col('has_salary') == 1, 'Có thông tin lương').otherwise('Khuyết/Chưa rõ lương'))]
    exploded = rows.withColumn('_dim', F.explode(F.array(*[F.struct(F.lit(n).alias('dimension'), c.alias('group_value')) for n,c in dims])))
    macro = exploded.groupBy('_dim.dimension', '_dim.group_value').agg(F.count('*').alias('raw_count'), F.sum('is_exact_rep').alias('exact_count'), F.sum('is_auto_rep').alias('auto_final_count'))
    export_csv(macro, root, 'stage3_before_after_macro.csv', ['dimension', F.desc('raw_count'), 'group_value'])
    stats = rows.groupBy('bootstrap_company').agg(F.count('*').alias('n_raw'), F.sum('is_exact_rep').alias('n_exact_unique'), F.sum('is_auto_rep').alias('n_auto_final'), F.max('is_agency').alias('is_agency'), F.sum('is_unresolved_exp').alias('_unres'), F.sum((1-F.col('has_req'))).alias('_req_miss'), F.sum('has_salary').alias('_sal'), F.expr('percentile(desc_len, 0.5)').alias('median_desc_len'), F.countDistinct('year').alias('n_years_active'))
    top_industry = rows.groupBy('bootstrap_company', 'industry').agg(F.count('*').alias('_count'), F.min('legacy_ordinal').alias('_first')).withColumn('_rank', F.row_number().over(Window.partitionBy('bootstrap_company').orderBy(F.desc('_count'), F.asc('_first')))).where('_rank = 1').select('bootstrap_company', F.col('industry').alias('top_industry'))
    profile = stats.join(top_industry, 'bootstrap_company')
    for name,num in [('exact_dup_rate', F.col('n_raw')-F.col('n_exact_unique')), ('near_dup_rate', F.col('n_exact_unique')-F.col('n_auto_final')), ('total_dup_rate', F.col('n_raw')-F.col('n_auto_final')), ('pct_unresolved_exp', F.col('_unres')), ('pct_missing_req', F.col('_req_miss')), ('pct_salary_disclosed', F.col('_sal'))]:
        profile = profile.withColumn(name, F.bround(num/F.col('n_raw'), 6))
    fields = ['bootstrap_company','n_raw','n_exact_unique','n_auto_final','exact_dup_rate','near_dup_rate','total_dup_rate','is_agency','pct_unresolved_exp','pct_missing_req','pct_salary_disclosed','median_desc_len','n_years_active','top_industry']
    profile = profile.select(*fields)
    assert profile.count() == 109320
    export_csv(profile, root, 'stage3_company_profiles.csv', [F.desc('n_raw'), 'bootstrap_company'])
    top8 = [r.industry for r in rows.groupBy('industry').agg(F.count('*').alias('_count'), F.min('legacy_ordinal').alias('_first')).orderBy(F.desc('_count'), '_first').limit(8).collect()]
    glm = rows.join(stats.select('bootstrap_company', 'n_raw'), 'bootstrap_company').select(F.conv(F.substring(F.md5('bootstrap_company'),1,12),16,10).cast('long').alias('company_id_hash'),'year', (1-F.col('is_exact_rep')).alias('is_exact_dup'), (1-F.col('is_auto_rep')).alias('is_auto_dup'), F.bround(F.log1p('n_raw'),4).alias('log_company_size'),'is_agency','has_salary','has_req','is_unresolved_exp', F.bround(F.log1p('desc_len'),4).alias('log_desc_len'), F.when((F.col('industry') == 'IT phần mềm') | F.col('industry').isin(top8), F.col('industry')).otherwise('Ngành khác').alias('industry_bucket'), 'legacy_ordinal')
    export_csv(glm.drop('legacy_ordinal'), root, 'stage3_glm_dataset.csv', ['company_id_hash','year','is_auto_dup'])
    if salary_policy == 'salary_v2':
        extended = glm.join(rows.select('legacy_ordinal', 'salary_status'), 'legacy_ordinal').drop('legacy_ordinal')
        export_csv(extended, root, 'glm_salary_extended_dataset.csv', ['company_id_hash','year','is_auto_dup'])
    hist = rows.groupBy('cluster_id').count().groupBy(F.col('count').alias('cluster_size')).agg(F.count('*').alias('n_clusters')).withColumn('total_jobs', F.col('cluster_size')*F.col('n_clusters')).select('cluster_size','n_clusters','total_jobs')
    export_csv(hist, root, 'stage3_graph_cluster_sizes.csv', ['cluster_size'])
    import shutil
    shutil.copy2(root/'reference/stage3_graph_sensitivity.csv', root/'sql/stage3_graph_sensitivity.csv')
    checks = {}
    for name, frame in [('stage3_before_after_macro.csv',macro),('stage3_company_profiles.csv',profile),('stage3_glm_dataset.csv',glm.drop('legacy_ordinal')),('stage3_graph_cluster_sizes.csv',hist)]:
        expected = csv_frame(spark, root/'reference'/name, frame.schema)
        actual = csv_frame(spark, root/'sql'/name, frame.schema)
        published = csv_frame(spark, root/'published_baseline'/name, frame.schema)
        checks[name] = {'sql_vs_reference': compare_frames(actual,expected), 'reference_vs_published':compare_frames(expected,published)}
        print('COMPARE ' + name + ' ' + json.dumps(checks[name],ensure_ascii=False), flush=True)
    result = {'status':'PASS','run_id':run_id,'score_policy':salary_policy,'rows':ROWS,'distinct_canonicals':canonicals,'redundant':ROWS-canonicals,'distinct_clusters':clusters,'invalid_canonical_targets':invalid,'mapping_diff':mapping_diff,'tables':checks,'seconds':round(perf_counter()-start,3),'architecture':'driver Union-Find; Spark SQL scoring, representative selection and aggregates'}
    if salary_policy == 'legacy' and any(d['left_only'] or d['right_only'] for check in checks.values() for d in check.values()):result['status']='MISMATCH'
    write_json(root/'sql/verification.json',result)
    rows.unpersist()
    assert result['status']=='PASS', 'Table differences must be resolved before Mongo publication.'


def publish_mapping(spark, root):
    result = json.loads((root/'sql/verification.json').read_text())
    assert result['status']=='PASS' and result['score_policy'] in ('legacy', 'salary_v2')
    run_id = root.name
    with MongoClient(os.environ['MONGO_URI']) as client:
        coll=client.tinix.canonical_mapping
        assert coll.count_documents({'run_id':run_id})==0, 'Refusing to overwrite an existing mapping run.'
        coll.create_index([('run_id',1),('id',1)],unique=True,name='run_id_id_unique')
        coll.create_index([('run_id',1),('canonical_id',1)],name='run_id_canonical_id')
    frame=spark.read.parquet(str(root/'sql/canonical_mapping.parquet'))
    save_mongo(frame,'canonical_mapping')
    loaded=read_mongo(spark,'canonical_mapping',frame.schema).where(F.col('run_id')==run_id)
    diff=compare_frames(frame,loaded)
    assert diff['left_only']==diff['right_only']==0,diff
    with MongoClient(os.environ['MONGO_URI']) as client:
        count=client.tinix.canonical_mapping.count_documents({'run_id':run_id})
        indexes=client.tinix.canonical_mapping.index_information()
    assert count==ROWS
    write_json(root/'mongo_mapping_verification.json',{'status':'PASS','run_id':run_id,'rows':count,'round_trip_diff':diff,'indexes':indexes,'active_run_not_changed':True})
    print('MONGO_MAPPING_PASS rows=606878; no historical collection replaced',flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--phase', choices=['reference', 'sql', 'reexport', 'publish'], required=True)
    args = parser.parse_args()
    root = args.root
    assert root.is_dir() and (root / 'baseline_hashes.json').is_file()
    spark = start_spark('Tinix-Canonical-Migration-' + args.phase)
    try:
        if args.phase == 'reference':
            assert not (root / 'reference/receipt.json').exists()
            compact = snapshot(spark, root)
            capture_reference(spark, root, compact)
        elif args.phase in ('sql', 'reexport'):
            run_sql(spark, root, resume=args.phase == 'reexport')
        else:
            publish_mapping(spark, root)
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
