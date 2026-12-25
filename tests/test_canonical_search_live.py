"""Read-only full-data search/flags, filter-before-pagination, cursor and cache scope."""
import json,sqlite3
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8088'
from src.web.canonical_mapping import MAPPING_RUN

def main():
 def get(params):
  with urlopen(BASE+'/api/jobs?'+urlencode(params),timeout=30) as r:return json.load(r),dict(r.headers)
 conn=sqlite3.connect(ROOT/'outputs/canonical_serving/runs'/MAPPING_RUN/'mapping.sqlite3')
 checks=[]
 try:
  assert conn.execute('SELECT count(*),sum(is_auto_canonical) FROM mapping').fetchone()==(606878,478693)
  for mode in ['contains','title_terms','bm25']:
   for q in ['','java']:
    p=dict(search_mode=mode,q=q,representative_only='true',limit=7,peek_pages=2)
    a,_=get(p);assert a['mapping_run_id']==MAPPING_RUN and a['representative_only']
    assert all(x['is_auto_canonical'] for x in a['items']) and len(a['items'])==7
    assert all(conn.execute('SELECT is_auto_canonical FROM mapping WHERE id=?',(x['id'],)).fetchone()==(1,) for x in a['items'])
    b,_=get({**p,'after':a['next_cursor']});assert len(b['items'])==7 and not {x['id'] for x in a['items']}&{x['id'] for x in b['items']}
    for changed in [dict(representative_only='false'),dict(mapping_run_id='other')]:
     try:get({**p,**changed,'after':a['next_cursor']})
     except HTTPError as e:assert e.code in (400,422)
     else:raise AssertionError('Foreign filter/mapping cursor accepted')
    if not q:
     expected=[r[0] for r in conn.execute('SELECT id FROM mapping WHERE is_auto_canonical=1 ORDER BY id LIMIT 14')]
     assert [x['id'] for x in a['items']+b['items']]==expected
    checks.append(f'{mode} q={q!r}: membership, full pages, disjoint keyset, cross-scope rejection')
  p=dict(search_mode='bm25',q='java',limit=30)
  a,_=get(p);b,_=get({**p,'representative_only':'true'})
  oldscores={x['id']:x['bm25_score'] for x in a['items']}
  assert all(x['bm25_score']==oldscores[x['id']] for x in b['items'] if x['id'] in oldscores)
  checks.append('BM25 retained-ID scores use unchanged historical statistics')
  _,h=get({**p,'representative_only':'true'});_,h2=get({**p,'representative_only':'true'})
  assert h2.get('x-tinix-cache')=='HIT'
  checks.append('public search Redis HIT with separate representative filter query key')
 finally:conn.close()
 out=ROOT/'outputs/step4_5b_20261225/canonical_http.json';out.write_text(json.dumps({'status':'PASS','checks':checks},indent=2));print('PASS',len(checks),'canonical HTTP checks')
if __name__=='__main__':main()
