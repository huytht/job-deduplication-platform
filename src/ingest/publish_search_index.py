"""Stream new Spark output into an immutable SQLite serving index. Atomic pointer publish."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import pyarrow.parquet as pq
from src.search_terms import fold, title_string


def records(folder):
    for path in sorted(folder.glob('part-*.parquet')):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=20000):
            yield from batch.to_pylist()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('run_dir',type=Path);parser.add_argument('--activate',action='store_true');args=parser.parse_args()
    run=args.run_dir.resolve();root=run.parents[1]
    if run.parent.name!='runs' or root.name!='search_index':raise SystemExit('Expected outputs/search_index/runs/<run_id>')
    metrics=json.loads((run/'spark_metrics.json').read_text());target=run/'search.sqlite3'
    if target.exists():raise SystemExit('Index already exists; use a new run')
    v2=metrics.get('schema_version')==2
    begin=time.perf_counter();conn=sqlite3.connect(run/'building.sqlite3')
    try:
        conn.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE jobs(job_id INTEGER PRIMARY KEY,title TEXT,title_terms TEXT,company_key TEXT,location_key TEXT,industry TEXT,year INTEGER); CREATE TABLE postings(term TEXT NOT NULL,job_id INTEGER NOT NULL,PRIMARY KEY(term,job_id)) WITHOUT ROWID; CREATE TABLE facets(field TEXT NOT NULL,value TEXT NOT NULL,count INTEGER NOT NULL,PRIMARY KEY(field,value)) WITHOUT ROWID;')
        if v2:
            conn.executescript('ALTER TABLE postings ADD COLUMN tf INTEGER NOT NULL DEFAULT 1; ALTER TABLE jobs ADD COLUMN title_length INTEGER NOT NULL DEFAULT 0; CREATE TABLE term_stats(term TEXT PRIMARY KEY,df INTEGER NOT NULL,total_tf INTEGER NOT NULL) WITHOUT ROWID;')
        # Batch transactions keep construction memory bounded.
        batch=[]
        for row in records(run/'documents'):
            batch.append((int(row['id']),row['job_title'],title_string(row['job_title']),fold(row['company_name']),fold(row['location']),row['job_industry'],int(row['year']) if row['year'] is not None else None))
            if len(batch)==20000:conn.executemany('INSERT INTO jobs(job_id,title,title_terms,company_key,location_key,industry,year) VALUES(?,?,?,?,?,?,?)',batch);conn.commit();batch=[]
        conn.executemany('INSERT INTO jobs(job_id,title,title_terms,company_key,location_key,industry,year) VALUES(?,?,?,?,?,?,?)',batch);conn.commit();batch=[]
        for row in records(run/'postings'):
            batch.append((row['term'],int(row['job_id']),int(row['tf'])) if v2 else (row['term'],int(row['job_id'])))
            if len(batch)==20000:conn.executemany('INSERT INTO postings VALUES(?,?,?)' if v2 else 'INSERT INTO postings VALUES(?,?)',batch);conn.commit();batch=[]
        conn.executemany('INSERT INTO postings VALUES(?,?,?)' if v2 else 'INSERT INTO postings VALUES(?,?)',batch)
        conn.executemany('INSERT INTO facets VALUES(?,?,?)',((r['field'],r['value'],int(r['count'])) for r in records(run/'facets')));conn.commit()
        if v2:
            conn.executemany('UPDATE jobs SET title_length=? WHERE job_id=?',((int(r['title_length']),int(r['job_id'])) for r in records(run/'lengths')))
            conn.executemany('INSERT INTO term_stats VALUES(?,?,?)',((r['term'],int(r['df']),int(r['total_tf'])) for r in records(run/'term_stats')))
            conn.commit()
            totals=conn.execute('SELECT sum(tf),count(*) FROM postings').fetchone()
            if totals[0]!=metrics['title_total_tokens'] or conn.execute('SELECT sum(title_length) FROM jobs').fetchone()[0]!=totals[0]:raise RuntimeError('BM25 token totals disagree')
            mismatch=conn.execute('SELECT count(*) FROM (SELECT p.term FROM postings p LEFT JOIN term_stats t ON t.term=p.term GROUP BY p.term HAVING count(*)!=max(t.df) OR sum(p.tf)!=max(t.total_tf) OR max(t.df) IS NULL)').fetchone()[0]
            if mismatch or conn.execute('SELECT sum(df) FROM term_stats').fetchone()[0]!=totals[1]:raise RuntimeError('BM25 document frequencies disagree')
        rows=conn.execute('SELECT count(*) FROM jobs').fetchone()[0];postings=conn.execute('SELECT count(*) FROM postings').fetchone()[0]
        sums=dict(conn.execute('SELECT field,sum(count) FROM facets GROUP BY field'))
        if rows!=metrics['rows'] or postings!=metrics['postings'] or any(n!=rows for n in sums.values()) or len(sums)!=3:raise RuntimeError('Spark/serving/facet counts disagree')
        if conn.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('SQLite integrity failure')
        metrics.update({'sqlite_publish_s':time.perf_counter()-begin,'facet_totals':sums,'distinct_terms':conn.execute('SELECT count(DISTINCT term) FROM postings').fetchone()[0]})
    finally:conn.close()
    os.replace(run/'building.sqlite3',target)
    manifest={**metrics,'run_id':run.name,'created_at':datetime.now(timezone.utc).isoformat(),'source_revision':'679c3a17347ff6ce769d9bf510c122a087493cf6','sqlite_bytes':target.stat().st_size,'sqlite_sha256':hashlib.file_digest(target.open('rb'),'sha256').hexdigest(),'coverage':'historical_tinix_only','search_semantics':'AND of exact title tokens, accents retained, +/# preserved'}
    (run/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    if args.activate:
        if manifest['rows']!=606878:raise RuntimeError('Refusing to activate an incomplete historical index')
        tmp=root/'current.tmp.json';tmp.write_text(json.dumps({'run_id':run.name},indent=2));os.replace(tmp,root/'current.json')
    print(json.dumps({'rows':metrics['rows'],'postings':metrics['postings'],'distinct_terms':metrics['distinct_terms'],'sqlite_publish_s':metrics['sqlite_publish_s'],'activated':args.activate}))


if __name__=='__main__':main()
