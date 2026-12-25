"""Build a new serving-only sidecar by streaming read-only Mongo source fields.
Refuses overwrites. Does not update Mongo or any existing research/index artifact.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from pymongo import MongoClient
from src.web.job_filter_fields import salary,experience,normalized,PARSER_POLICY_VERSION

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--activate',action='store_true');args=parser.parse_args()
    index_root=Path(__file__).resolve().parents[2]/'outputs/search_index';index_run=json.loads((index_root/'current.json').read_text())['run_id']
    root=args.output;root.mkdir(parents=True,exist_ok=True);target=root/'filters.sqlite3'
    if target.exists():raise SystemExit('Refusing overwrite; choose a new output directory')
    db=MongoClient(os.environ['MONGO_URI'],serverSelectionTimeoutMS=5000).tinix
    conn=sqlite3.connect(target)
    conn.executescript('CREATE TABLE members(job_id INTEGER,field TEXT,band TEXT,PRIMARY KEY(job_id,field,band)) WITHOUT ROWID; CREATE TABLE facets(field TEXT,band TEXT,raw TEXT,PRIMARY KEY(field,band,raw)) WITHOUT ROWID; CREATE TABLE education(value TEXT PRIMARY KEY,label TEXT);')
    statuses={f:Counter() for f in ('salary','experience_level')};audit={f:Counter() for f in ('salary','experience_level','education_level')};count=0;digest=hashlib.sha256();batch=[]
    for row in db.jobs_raw.find({}, {'salary':1,'experience_level':1,'education_level':1}).sort('_id',1).batch_size(3000):
        count+=1;digest.update((json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode());job_id=row['_id']
        for field,fn,key in [('salary',salary,'salary_band'),('experience_level',experience,'experience_band')]:
            raw=row.get(field);status,bands=fn(raw);statuses[field][status]+=1;audit[field][json.dumps(raw,ensure_ascii=False)]+=1
            for band in bands:
                batch.append((job_id,key,band));conn.execute('INSERT OR IGNORE INTO facets VALUES(?,?,?)',(field,band,json.dumps(raw,ensure_ascii=False)))
        raw=row.get('education_level');edu=normalized(raw);audit['education_level'][json.dumps(raw,ensure_ascii=False)]+=1
        if edu:
            batch.append((job_id,'education',edu));conn.execute('INSERT OR IGNORE INTO education VALUES(?,?)',(edu,str(raw).strip()));conn.execute('INSERT OR IGNORE INTO facets VALUES(?,?,?)',('education_level',edu,json.dumps(raw,ensure_ascii=False)))
        if count%3000==0:conn.executemany('INSERT INTO members VALUES(?,?,?)',batch);conn.commit();batch=[]
    conn.executemany('INSERT INTO members VALUES(?,?,?)',batch);conn.execute('CREATE INDEX member_filter ON members(field,band,job_id)');conn.commit()
    conn.execute('ATTACH DATABASE ? AS source_index',((index_root/'runs'/index_run/'search.sqlite3').resolve().as_uri()+'?mode=ro&immutable=1',))
    assert count==conn.execute('SELECT count(*) FROM source_index.jobs').fetchone()[0]==606878
    assert conn.execute('SELECT count(DISTINCT job_id) FROM members').fetchone()[0]==count
    assert conn.execute('SELECT count(*) FROM (SELECT DISTINCT job_id FROM members EXCEPT SELECT job_id FROM source_index.jobs)').fetchone()[0]==0
    assert conn.execute('SELECT count(*) FROM (SELECT job_id FROM source_index.jobs EXCEPT SELECT DISTINCT job_id FROM members)').fetchone()[0]==0
    assert conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok';conn.close()
    meta={'version':2,'parser_policy_version':PARSER_POLICY_VERSION,'index_run':index_run,'rows':count,'created_at':datetime.now(timezone.utc).isoformat(),'source_fields_sha256':digest.hexdigest(),'statuses':statuses,'sqlite_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'policy':'Conservative explicit VND monthly only; query half-open bands intersect source closed ranges. No-period and USD/year excluded. Experience Không is unknown; no-experience requires explicit wording. Education NFC casefold exact match.'}
    (root/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n');(root/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n');
    if args.activate:
        if root.parent.name!='runs' or root.parents[1].name!='product_job_filters':raise ValueError('Expected product_job_filters/runs/<run_id>')
        pointer=root.parents[1]/'current.tmp.json';pointer.write_text(json.dumps({'run_id':root.name})+'\n');os.replace(pointer,root.parents[1]/'current.json')
    print(json.dumps(meta,ensure_ascii=False))
if __name__=='__main__':main()
