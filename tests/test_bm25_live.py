"""Read-only HTTP ranking, score, cursor and filter checks on the active full index."""
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.web.search_index import SearchIndex

ROOT=Path(__file__).resolve().parents[1]


def main():
    service=SearchIndex(ROOT/'outputs/search_index');checks=[]
    def get(params):return json.load(urlopen('http://127.0.0.1:8088/api/jobs?'+urlencode(params),timeout=15))
    status=json.load(urlopen('http://127.0.0.1:8088/api/search-index'));assert status['bm25_available'];checks.append('complete BM25 index exposed')
    for q,location in [('java',''),('kế toán','Hà Nội'),('c++',''),('nhân viên','Hồ Chí Minh'),('missing_z8877','')]:
        params={'q':q,'location':location,'search_mode':'bm25','limit':10};result=get(params)
        expected,meta,_=service.ranked(q=q,location=location,limit=21)
        assert result['index_run']==meta['run_id']
        assert [r['id'] for r in result['items']]==[r['id'] for r in expected[:10]]
        assert [r['bm25_score'] for r in result['items']]==[r['score'] for r in expected[:10]]
        checks.append('HTTP preserves ranked IDs and scores: '+q)
        if result['next_cursor']:
            second=get({**params,'after':result['next_cursor']})
            assert [r['id'] for r in second['items']]==[r['id'] for r in expected[10:20]]
            checks.append('score cursor page matches reference: '+q)
            try:get({**params,'q':q+' another','after':result['next_cursor']})
            except HTTPError as e:assert e.code==422
            else:raise AssertionError('foreign-query cursor accepted')
    for after in ['not-a-cursor','e30']:
        try:get({'q':'java','search_mode':'bm25','after':after})
        except HTTPError as e:assert e.code==422
        else:raise AssertionError('bad cursor accepted')
    checks.append('malformed and foreign-query cursors rejected')
    browsed=get({'search_mode':'bm25','limit':10});assert len(browsed['items'])==10 and browsed['next_cursor'];checks.append('empty keyword browses by ID')
    report={'checks':checks,'passed':len(checks),'read_only':True};(ROOT/'outputs/search_index/bm25_validation/http_checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
