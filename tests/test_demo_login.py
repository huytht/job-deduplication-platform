"""Local demo authentication, with in-memory data only."""
import os
import unittest
from unittest.mock import patch
from pathlib import Path
from fastapi import FastAPI
from test_product_api import FakeDatabase, ApiClient
from src.web.auth import AuthService
from src.web.product_api import create_product_router

class DemoLoginTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'TINIX_DEMO_LOGIN':'1', 'TINIX_DEMO_ALLOWED_IPS':'testclient'})
        self.env.start(); self.addCleanup(self.env.stop)
        self.db = FakeDatabase(); self.auth = AuthService(self.db, proxy_token='proxy-secret')
        app=FastAPI(); app.include_router(create_product_router(self.db,self.auth,Path('/tmp/tinix-demo-test')))
        self.client=ApiClient(app)
        self.headers={'Host':'localhost','Origin':'http://localhost'}
    def login(self,role='viewer',headers=None):
        return self.client.post('/api/auth/login',json={'demo_role':role},headers=headers or self.headers)
    def test_disabled_by_default(self):
        with patch.dict(os.environ,{'TINIX_DEMO_LOGIN':'0'}):
            self.assertEqual(self.login().status_code,403)
            self.assertEqual(self.client.get('/api/auth/me',headers=self.headers).json()['demo_roles'],[])
    def test_all_roles_use_real_sessions_and_reuse_accounts(self):
        for role in ['viewer','reviewer','publisher','admin']:
            r=self.login(role);self.assertEqual(r.status_code,200,r.json());self.assertEqual(r.json()['user']['role'],role)
            self.assertNotIn('password',str(r.json()));self.assertTrue(r.json()['csrf_token'])
        self.assertEqual(len(self.db.app_users.rows),4)
        self.assertEqual(len(self.db.app_sessions.rows),1)
        self.assertEqual(self.login('viewer').status_code,200)
        self.assertEqual(len(self.db.app_users.rows),4)
    def test_successful_role_switches_do_not_exhaust_failure_budget(self):
        for role in ['viewer','reviewer','publisher','admin'] * 3:
            self.assertEqual(self.login(role).status_code,200)
        self.assertEqual(len(self.db.app_sessions.rows),1)
        self.assertEqual(self.login('root').status_code,422)
        self.assertEqual(self.login('viewer').status_code,200)
        self.assertEqual(self.auth.login_limiter.retry_after('demo:testclient'),0)
    def test_proxy_foreign_origin_and_remote_host_denied(self):
        for extra in [{'X-Forwarded-Proto':'https'},{'Forwarded':'for=127.0.0.1'},{'X-Tinix-Proxy':'proxy-secret'}, {'Origin':'http://evil.test'}, {'Host':'public.example'}]:
            self.assertEqual(self.login(headers={**self.headers,**extra}).status_code,403)
        self.assertEqual(len(self.db.app_users.rows),0)
    def test_untrusted_peer_and_missing_origin_denied(self):
        with patch.dict(os.environ,{'TINIX_DEMO_ALLOWED_IPS':''}):
            self.assertEqual(self.login().status_code,403)
        self.assertEqual(self.login(headers={'Host':'localhost'}).status_code,403)
    def test_invalid_role_and_disabled_or_colliding_account(self):
        self.assertEqual(self.login('root').status_code,422)
        self.assertEqual(self.login().status_code,200)
        self.db.app_users.rows[0]['active']=False
        self.assertEqual(self.login().status_code,403)
        self.db.app_users.rows[0]['active']=True;self.db.app_users.rows[0]['demo_account']=False
        self.assertEqual(self.login().status_code,403)
    def test_rate_limit_and_viewer_rbac_unchanged(self):
        r=self.login(); csrf=r.json()['csrf_token']
        self.assertEqual(self.client.get('/api/admin/users',headers=self.headers).status_code,403)
        for _ in range(8): self.login('root')
        self.assertEqual(self.login().status_code,429)
        self.assertEqual(self.client.post('/api/auth/logout',headers={**self.headers,'X-CSRF-Token':csrf}).status_code,200)

if __name__=='__main__':unittest.main(verbosity=2)
