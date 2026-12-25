"""Read-only HTTP integration against the complete Spark-built title index."""
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.web.search_index import SearchIndex
from src.web.industry_labels import grouped_industries

ROOT=Path(__file__).resolve().parents[1]


def main():
    service=SearchIndex(ROOT/'outputs/search_index');checks=[]
    def get(path):return json.load(urlopen('http://127.0.0.1:8088'+path,timeout=10))
    status=get('/api/search-index');assert status['available'] and status['rows']==606878;checks.append('complete index available')
    for query,location in [('java',''),('kế toán','Hà Nội'),('c++',''),('nhân viên','Hồ Chí Minh'),('not_exists_zz_8877','')]:
        params={'q':query,'location':location,'search_mode':'title_terms','limit':10}
        data=get('/api/jobs?'+urlencode(params));expected,_=service.search(q=query,location=location,limit=11)
        assert [r['id'] for r in data['items']]==expected[:10],params
        assert data['search_semantics']=='title_terms';checks.append('indexed HTTP matches serving reference: '+query+' / '+location)
        if data['next_cursor']:
            params['after']=data['next_cursor'];page2=get('/api/jobs?'+urlencode(params));assert not(set(x['id'] for x in data['items'])&set(x['id'] for x in page2['items']));checks.append('disjoint cursor page: '+query)
    filters=get('/api/jobs-filters');raw_counts=service.industry_counts();_,counts=grouped_industries(raw_counts,raw_counts);assert filters['title_index_available'] and all(v==counts[k] for k,v in filters['industry_counts'].items());checks.append('Web facet counts equal MapReduce output')
    (ROOT/'outputs/search_index/http_checks.json').write_text(json.dumps({'passed':len(checks),'checks':checks},ensure_ascii=False,indent=2));print('PASS',len(checks),'read-only index HTTP checks')


if __name__=='__main__':main()
