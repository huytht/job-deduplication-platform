"""Read-only real-data ASGI acceptance of all search modes, no live-server restart."""
import asyncio
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from src.web.app import app,ROOT,db
from src.web.search_index import SearchIndex
from src.web.job_filter_fields import salary,experience,normalized

async def get(path,params=None):
    sent=[]
    async def receive():return {'type':'http.request','body':b'','more_body':False}
    async def send(message):sent.append(message)
    await app({'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'GET','scheme':'http','path':path,'raw_path':path.encode(),'query_string':urlencode(params or {}).encode(),'root_path':'','headers':[],'client':('127.0.0.1',1),'server':('localhost',80)},receive,send)
    status=next(m['status'] for m in sent if m['type']=='http.response.start')
    payload=json.loads(b''.join(m.get('body',b'') for m in sent if m['type']=='http.response.body'))
    return status,payload

async def main():
    index=SearchIndex(ROOT/'outputs/search_index');conn,meta=index.connect();index.job_filters.attach(conn)
    conn.set_progress_handler(None,0)  # Exhaustive offline ID audit, not a serving query.
    assert conn.execute('SELECT count(DISTINCT job_id) FROM jobfilters.members').fetchone()[0]==606878
    for sql in ['SELECT job_id FROM jobs EXCEPT SELECT DISTINCT job_id FROM jobfilters.members','SELECT DISTINCT job_id FROM jobfilters.members EXCEPT SELECT job_id FROM jobs']:
        assert conn.execute('SELECT count(*) FROM ('+sql+')').fetchone()[0]==0
    conn.close();checks=[]
    status,options=await get('/api/jobs-filters');assert status==200 and options['advanced_filters_available'];assert len(options['education_options'])==10
    for mode in ['contains','title_terms','bm25']:
        params=dict(q='nhân viên',search_mode=mode,salary_band='10_20',experience_band='1_3',education='Đại học',limit=4)
        status,p=await get('/api/jobs',params);assert status==200,(mode,status,p);assert len(p['items'])==4,(mode,p)
        params['after']=p['next_cursor'];status,p2=await get('/api/jobs',params);assert status==200,(mode,status,p2)
        assert not ({r['id'] for r in p['items']} & {r['id'] for r in p2['items']})
        for row in p['items']+p2['items']:
            raw=db.jobs_raw.find_one({'_id':row['id']},{'salary':1,'experience_level':1,'education_level':1})
            assert '10_20' in salary(raw['salary'])[1] and '1_3' in experience(raw['experience_level'])[1] and normalized(raw['education_level'])=='đại học'
        checks.append({'mode':mode,'first_ids':[r['id'] for r in p['items']],'second_ids':[r['id'] for r in p2['items']]})
        if mode=='bm25':
            params['salary_band']='gte30';status,_=await get('/api/jobs',params);assert status==422
    status,_=await get('/api/jobs',{'salary_band':'invalid'});assert status==422
    with patch('src.web.job_filter_fields.JobFilterFields.connect',side_effect=FileNotFoundError('test unavailable')):
        for mode in ['contains','title_terms','bm25']:
            status,payload=await get('/api/jobs',dict(q='nhân viên',search_mode=mode,salary_band='10_20'));assert status==503,(status,payload)
        status,payload=await get('/api/jobs-filters');assert status==200 and not payload['advanced_filters_available']
    result={'status':'PASS','parser_policy_version':2,'snapshot':index.job_filters.snapshot().name,'exact_id_coverage':606878,'unavailable_all_modes_503':True,'bm25_changed_filter_422':True,'checks':checks,'education_options':options['education_options']}
    (index.job_filters.snapshot()/'live_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':asyncio.run(main())
