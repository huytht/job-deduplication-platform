"""Live product acceptance over HTTP. Never prints credentials/tokens.
Run on WSL after bootstrap. Cleans only its temporary users and saved records.
"""
from http.cookiejar import CookieJar
import json
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = 'http://127.0.0.1:8088'
ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = json.loads((ROOT/'.secrets/ui_accounts.json').read_text())


class Client:
    def __init__(self):
        self.jar = CookieJar()
        self.open = build_opener(HTTPCookieProcessor(self.jar)).open
        self.csrf = None

    def request(self, path, method='GET', data=None, csrf=True, origin=BASE):
        headers = {'Origin': origin}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if csrf and self.csrf:
            headers['X-CSRF-Token'] = self.csrf
        request = Request(BASE+path, method=method, headers=headers,
                          data=json.dumps(data).encode() if data is not None else None)
        try:
            response = self.open(request, timeout=60)
        except HTTPError as error:
            response = error
        body = response.read()
        try:
            value = json.loads(body)
        except ValueError:
            value = body.decode(errors='replace')
        return response.code, value

    def login(self, username, password):
        status, body = self.request('/api/auth/login', 'POST', {'username':username,'password':password})
        assert status == 200, (status, body)
        self.csrf = body['csrf_token']
        return body['user']


def check(condition, label, results):
    assert condition, label
    results.append(label)
    print('PASS',label)


def main():
    results, clients, skipped = [], [], []
    temporary = 'qa_product_'+str(int(time.time()))
    admin = Client();clients.append(admin)
    saved_job = None; viewer = None; tested_admin_id = None; saved_preexisting = False
    try:
        anonymous = Client()
        check(anonymous.request('/api/auth/me')[1]['user'] is None,'anonymous identity',results)
        check(anonymous.request('/api/saved-jobs')[0] == 401,'anonymous saved denied401',results)
        check(anonymous.request('/api/pairs')[0] == 401,'anonymous review denied401',results)
        account = next(a for a in ACCOUNTS if a['role']=='admin')
        admin.login(account['username'],account['password'])
        check(any(c.name=='tinix_session' and c.has_nonstandard_attr('HttpOnly') for c in admin.jar),'HttpOnly session cookie',results)
        viewer = Client();clients.append(viewer)
        account = next(a for a in ACCOUNTS if a['role']=='viewer')
        viewer.login(account['username'],account['password'])
        check(viewer.request('/api/pairs')[0]==403,'viewer review denied403',results)
        check(viewer.request('/api/publish','POST')[0]==403,'viewer publish denied403',results)
        check(viewer.request('/api/admin/users')[0]==403,'viewer administration denied403',results)
        status, jobs = anonymous.request('/api/jobs?limit=5')
        check(status==200 and len(jobs['items'])==5,'public job list',results)
        job_id = jobs['items'][0]['id']
        check(anonymous.request('/api/jobs/'+str(job_id))[0]==200,'public job detail',results)
        if jobs.get('next_cursor'):
            from urllib.parse import urlencode
            status, page2=anonymous.request('/api/jobs?'+urlencode({'limit':5,'after':jobs['next_cursor']}))
            check(status==200 and not ({r['id'] for r in jobs['items']} & {r['id'] for r in page2['items']}),'cursor pages disjoint',results)
        status, filtered=anonymous.request('/api/jobs?year=2026&limit=5')
        check(status==200 and all(str(r['year'])=='2026' for r in filtered['items']),'year filter correct',results)
        check(viewer.request('/api/saved-jobs/'+str(job_id),'PUT',csrf=False)[0]==403,'missing CSRF denied403',results)
        check(viewer.request('/api/saved-jobs/'+str(job_id),'PUT',origin='https://invalid.example')[0]==403,'foreign origin denied403',results)
        before=viewer.request('/api/saved-jobs')[1]['items']
        already=any(r['id']==job_id for r in before)
        saved_preexisting = any(r['id']==job_id for r in viewer.request('/api/saved-jobs')[1]['items'])
        check(viewer.request('/api/saved-jobs/'+str(job_id),'PUT')[0]==200,'save job',results)
        saved_job=job_id if not already else None
        check(viewer.request('/api/saved-jobs/'+str(job_id),'PUT')[0]==200,'idempotent save',results)
        mine=viewer.request('/api/saved-jobs')[1]['items']
        check(sum(r['id']==job_id for r in mine)==1,'saved job unique',results)
        check(not any(r['id']==job_id for r in admin.request('/api/saved-jobs')[1]['items']),'saved jobs isolated by user',results)
        password=secrets.token_urlsafe(24)
        status, created=admin.request('/api/admin/users','POST',{'username':temporary,'display_name':'Kiểm thử tạm','role':'viewer','password':password})
        check(status in (200,201),'admin creates user',results)
        user=created['user']; other=Client();clients.append(other)
        other.login(temporary,password)
        status,listed=admin.request('/api/admin/users')
        check(status==200 and all('password_hash' not in u for u in listed['items']),'admin list hides hashes',results)
        new_password=secrets.token_urlsafe(24)
        check(other.request('/api/auth/password','POST',{'current_password':password,'new_password':new_password})[0]==200,'password change',results)
        other=Client();clients.append(other);other.login(temporary,new_password)
        check(admin.request('/api/admin/users/'+user['id'],'PATCH',{'active':False})[0]==200,'admin disables user',results)
        check(other.request('/api/saved-jobs')[0]==401,'disabled session rejected',results)
        active_admins = [u for u in listed['items'] if u.get('active') and u.get('role') == 'admin']
        if len(active_admins) != 1:
            skipped.append('last-admin mutation guard: multiple existing active admins; unit coverage retained')
            print('SKIP', skipped[-1])
        else:
            tested_admin_id = active_admins[0]['id']
            check(admin.request('/api/admin/users/'+tested_admin_id,'PATCH',{'active':False})[0] in (400,409),'last admin protected',results)
        status, _ = viewer.request('/api/auth/logout','POST')
        check(status==200 and viewer.request('/api/saved-jobs')[0]==401,'logout invalidates session',results)
    finally:
        if viewer and saved_job is not None and not saved_preexisting:
            account=next(a for a in ACCOUNTS if a['role']=='viewer')
            try:
                viewer.login(account['username'],account['password'])
                viewer.request('/api/saved-jobs/'+str(saved_job),'DELETE')
            except Exception:
                pass
        for client in clients:
            try:client.request('/api/auth/logout','POST')
            except Exception:pass
        if tested_admin_id is not None:
            restore = 'db.getSiblingDB("tinix").app_users.updateOne({_id:ObjectId('+json.dumps(tested_admin_id)+')},{$set:{active:true}});'
            subprocess.run(['python3','docker/mongo_admin.py','--eval',restore],cwd=ROOT,check=True,capture_output=True)
        # No source/review data changes. Remove only this test-created user/state.
        code='const t=db.getSiblingDB("tinix");const ids=t.app_users.find({username:'+json.dumps(temporary)+'},{_id:1}).toArray().map(u=>u._id);t.app_sessions.deleteMany({user_id:{$in:ids}});t.app_saved_jobs.deleteMany({user_id:{$in:ids}});t.app_users.deleteMany({username:'+json.dumps(temporary)+'});'
        subprocess.run(['python3','docker/mongo_admin.py','--eval',code],cwd=ROOT,check=True,capture_output=True)
    output=ROOT/'outputs/product/acceptance.json'
    output.write_text(json.dumps({'passed':len(results),'checks':results,'skipped':skipped,'temporary_user_cleaned':True},ensure_ascii=False,indent=2)+'\n')
    print('Acceptance output:',output)


if __name__ == '__main__':
    main()
