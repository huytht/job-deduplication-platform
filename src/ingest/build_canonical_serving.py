"""Add a versioned SQLite membership sidecar, leaving BM25 corpus statistics intact."""
import argparse,hashlib,json,os,sqlite3
from pathlib import Path
from pymongo import MongoClient
from src.web.canonical_mapping import MAPPING_RUN,REPRESENTATIVES

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('outputs/canonical_serving'));p.add_argument('--activate',action='store_true');a=p.parse_args()
 run=a.root/'runs'/MAPPING_RUN;run.mkdir(parents=True,exist_ok=False)
 target=run/'mapping.sqlite3';conn=sqlite3.connect(target)
 try:
  conn.executescript('CREATE TABLE mapping(id INTEGER PRIMARY KEY,canonical_id INTEGER NOT NULL,is_auto_canonical INTEGER NOT NULL CHECK(is_auto_canonical IN(0,1)));')
  with MongoClient(os.environ['MONGO_URI']) as client:
   coll=client.tinix.canonical_mapping
   assert coll.count_documents({'run_id':MAPPING_RUN})==606878
   cursor=coll.find({'run_id':MAPPING_RUN},{'_id':0,'id':1,'canonical_id':1}).batch_size(10000)
   conn.executemany('INSERT INTO mapping VALUES(?,?,?)',((int(r['id']),int(r['canonical_id']),int(r['id']==r['canonical_id'])) for r in cursor));conn.commit()
  conn.execute('CREATE INDEX canonical_flag_id ON mapping(is_auto_canonical,id)')
  conn.execute('CREATE INDEX canonical_target ON mapping(canonical_id,id)');conn.commit()
  rows,reps=conn.execute('SELECT count(*),sum(is_auto_canonical) FROM mapping').fetchone()
  assert (rows,reps)==(606878,REPRESENTATIVES)
  assert conn.execute('SELECT count(*) FROM mapping a LEFT JOIN mapping b ON a.canonical_id=b.id WHERE b.id IS NULL OR b.is_auto_canonical!=1').fetchone()[0]==0
  assert conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 finally:conn.close()
 manifest={'mapping_run_id':MAPPING_RUN,'rows':rows,'representatives':reps,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'semantics':'Membership filter before limit/keyset; BM25 uses full historical corpus statistics.','source':'tinix.canonical_mapping'}
 (run/'manifest.json').write_text(json.dumps(manifest,indent=2))
 if a.activate:
  temp=a.root/'current.tmp';temp.write_text(json.dumps({'mapping_run_id':MAPPING_RUN}));temp.replace(a.root/'current.json')
 print(json.dumps(manifest))
if __name__=='__main__':main()
