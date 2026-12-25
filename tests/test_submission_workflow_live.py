"""Sequential live HTTP workflow test. Removes only its own prefixed fixtures."""
import json
from pathlib import Path
import secrets
import subprocess
import time
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_product_live import Client, ACCOUNTS, ROOT


def main():
    prefix='qa_flow_'+str(int(time.time()))
    checks=[];ids=[];clients=[]
    def check(ok,label):
        assert ok,label
        checks.append(label);print('PASS',label,flush=True)
    def login(role):
        c=Client();a=next(a for a in ACCOUNTS if a['role']==role);c.login(a['username'],a['password']);clients.append(c);return c
    def act(c,row,name,**kw):
        return c.request('/api/submissions/'+row['id']+'/actions','POST',{'expected_version':row['version'],'action':name,**kw})
    try:
        anon=Client();owners=[]
        for suffix in ('a','b'):
            c=Client();clients.append(c);pw=secrets.token_urlsafe(24);username=prefix+suffix
            check(c.request('/api/auth/register','POST',{'username':username,'display_name':'Kiểm thử luồng','password':pw,'role':'admin'})[0]==422,'registration cannot set role '+suffix)
            status,b=c.request('/api/auth/register','POST',{'username':username,'display_name':'Kiểm thử luồng','password':pw})
            check(status==201 and b['user']['role']=='viewer','registration viewer '+suffix)
            c.login(username,pw);owners.append(c)
        a,b=owners;reviewer=login('reviewer');publisher=login('publisher')
        check(anon.request('/api/submissions')[0]==401,'anonymous submissions401')
        status,row=a.request('/api/submissions','POST',{'content':{} });check(status==201,'create private partial draft');ids.append(row['id'])
        check(b.request('/api/submissions/'+row['id'])[0]==404,'other owner private404')
        check(reviewer.request('/api/submissions/'+row['id'])[0]==404,'staff cannot inspect private draft')
        check(act(a,row,'submit')[0]==422,'incomplete submit422')
        raw=anon.request('/api/jobs/1')[1]['job']
        keys=('company_name','job_title','year','job_industry','location','experience_level','salary','job_description','requirements')
        content={k:raw.get(k) or '' for k in keys};content['year']=int(raw['year'])
        check(a.request('/api/submissions/'+row['id'],'PATCH',{'expected_version':row['version'],'content':content},csrf=False)[0]==403,'write requires CSRF')
        old=row['version'];status,row=a.request('/api/submissions/'+row['id'],'PATCH',{'expected_version':old,'content':content});check(status==200,'edit content')
        check(a.request('/api/submissions/'+row['id'],'PATCH',{'expected_version':old,'content':content})[0]==409,'stale edit409')
        status,row=act(a,row,'analyze');check(status==200 and any(c['reference']=='tinix:1' and c['exact_match'] for c in row['analysis']['candidates']),'bounded comparison finds exact source')
        status,row=act(a,row,'submit');check(status==200 and row['status']=='submitted','submit')
        check(a.request('/api/admin/submissions')[0]==403,'viewer queue403')
        check(act(a,row,'approve',reason='Không được tự duyệt')[0]==403,'viewer cannot approve')
        status,row=act(reviewer,row,'start_review',reason='Tiếp nhận');check(status==200,'reviewer receives')
        status,row=act(reviewer,row,'request_changes',reason='Cần xác nhận nội dung');check(status==200 and row['status']=='needs_changes','request changes')
        status,row=a.request('/api/submissions/'+row['id'],'PATCH',{'expected_version':row['version'],'content':content});check(status==200 and row.get('analysis') is None,'edit clears stale comparison')
        status,row=act(a,row,'submit');check(status==200,'resubmit')
        status,row=act(reviewer,row,'approve',reason='Kiểm thử duyệt, chưa xác nhận chất lượng thực tế');check(status==200,'reviewer approve')
        check(act(reviewer,row,'publish',reason='Không đủ quyền')[0]==403,'reviewer publish403')
        check(anon.request('/api/published-jobs/'+row['id'])[0]==404,'approved not public')
        status,row=act(publisher,row,'publish',reason='Công bố thử nghiệm');check(status==200 and row['status']=='published','publisher publishes')
        status,public=anon.request('/api/published-jobs/'+row['id']);check(status==200 and 'timeline' not in public and 'owner_username' not in public,'public projection excludes private audit')
        from urllib.parse import urlencode
        status, found=anon.request('/api/published-jobs?'+urlencode({'q':str(content['job_title'])[:30],'location':content['location']}))
        check(status==200 and any(x['id']==row['id'] for x in found['items']),'published keyword and location search')
        status, missing=anon.request('/api/published-jobs?'+urlencode({'q':'[not_a_regex_987]'}))
        check(status==200 and not missing['items'],'public keyword is escaped literal')
        check(len(row['timeline'])>=8 and row['timeline'][-1]['actor']=='publisher','timeline uses authenticated actors')
        status,row=act(publisher,row,'archive',reason='Kết thúc thử');check(status==200 and anon.request('/api/published-jobs/'+row['id'])[0]==404,'archive removes public access')
        status,second=a.request('/api/submissions','POST',{'content':content});ids.append(second['id']);status,second=act(a,second,'submit')
        candidate=second['analysis']['candidates'][0]['reference']
        check(act(reviewer,second,'mark_duplicate',reason='Đối chiếu thử',duplicate_of='tinix:999999999')[0]==422,'duplicate target must be saved candidate')
        status,second=act(reviewer,second,'mark_duplicate',reason='Khớp với nguồn kiểm thử',duplicate_of=candidate);check(status==200 and second['duplicate_of']==candidate,'duplicate decision traceable')
        status,third=a.request('/api/submissions','POST',{'content':{}});ids.append(third['id']);status,third=act(a,third,'withdraw');check(status==200 and third['status']=='withdrawn','owner withdraws draft')
    finally:
        for c in clients:
            try:c.request('/api/auth/logout','POST')
            except Exception:pass
        js='const t=db.getSiblingDB("tinix");const users=t.app_users.find({username:{$regex:'+json.dumps('^'+prefix)+'}},{_id:1}).toArray().map(x=>x._id);t.job_submissions.deleteMany({owner_id:{$in:users}});t.app_sessions.deleteMany({user_id:{$in:users}});t.app_saved_jobs.deleteMany({user_id:{$in:users}});t.app_users.deleteMany({_id:{$in:users}});'
        subprocess.run(['python3','docker/mongo_admin.py','--eval',js],cwd=ROOT,check=True,capture_output=True)
    out=ROOT/'outputs/product_workflow/live_checks.json';out.write_text(json.dumps({'passed':len(checks),'checks':checks,'fixture_prefix':prefix,'cleaned':True},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
