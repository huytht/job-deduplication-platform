"""Exercise private demo data routing with two separate browser cookie jars."""
import os
import unittest
from collections import defaultdict
from unittest.mock import patch

from fastapi import FastAPI

from src.web.auth import AuthService
from src.web.demo_workspace import WorkspaceDB, WorkspaceMiddleware, current, WORKSPACE_COOKIE
from src.web.product_api import create_product_router
from test_product_api import FakeDatabase, FakeCollection, ApiClient


class IndexedCollection(FakeCollection):
    def create_index(self, *args, **kwargs):
        pass


class Lab(defaultdict):
    name = "career_demo"


class DemoWorkspaceTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, CAREER_DEMO_HOST="testserver")
        env.start()
        self.addCleanup(env.stop)
        self.main = FakeDatabase()
        self.main.name = "tinix"
        self.lab = Lab(IndexedCollection)
        self.lab.client = {"tinix": defaultdict(FakeCollection)}
        self.db = WorkspaceDB(self.main, self.lab)
        app = FastAPI()
        auth = AuthService(self.db, proxy_token="test-proxy")
        app.state.workspaces = self.db
        app.state.demo_auth = auth
        app.add_middleware(WorkspaceMiddleware, db=self.db)
        app.include_router(create_product_router(self.db, auth))
        self.a, self.b = ApiClient(app), ApiClient(app)
        self.headers = {"Origin": "https://testserver", "X-Tinix-Proxy": "test-proxy",
                        "X-Forwarded-Proto": "https"}

    def login(self, client, role):
        response = client.post("/api/auth/login", headers=self.headers, json={"demo_role": role})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["user"]["role"], role)
        return {**self.headers, "X-CSRF-Token": response.json()["csrf_token"]}

    def test_roles_and_scoped_sessions(self):
        for role in ("viewer", "reviewer", "publisher", "admin"):
            h = self.login(self.a, role)
            self.assertEqual(self.a.get("/api/auth/me", headers=h).json()["user"]["role"], role)
            self.assertEqual(self.a.post("/api/auth/logout", headers=h).status_code, 200)
        self.assertEqual(len(self.db.slots), 1)
        self.assertEqual(len(self.lab["w0_app_users"].rows), 4)
        self.assertFalse(self.main.app_users.rows)
        self.assertFalse(self.main.app_sessions.rows)
        self.assertIsNone(current.get())
        self.assertEqual(next(iter(self.db.slots.values())).busy, 0)

    def test_isolation_and_expiry(self):
        self.login(self.a, "viewer")
        h = self.login(self.b, "admin")
        self.assertNotEqual(self.a.cookies[WORKSPACE_COOKIE], self.b.cookies[WORKSPACE_COOKIE])
        self.assertEqual(len(self.lab["w1_app_users"].rows), 1)
        for url in ("/api/admin/users", "/api/auth/password", "/api/publish"):
            self.assertEqual(self.b.post(url, headers=h, json={}).status_code, 403)
        self.db.slots[self.b.cookies[WORKSPACE_COOKIE]].expires = 0
        self.assertEqual(self.b.get("/api/auth/me", headers=h).status_code, 401)
        self.login(self.b, "reviewer")
        self.assertEqual(self.lab["w1_app_users"].rows[0]["role"], "reviewer")

    def test_host_restriction(self):
        for h in ({}, {**self.headers, "Host": "other.test"}):
            self.assertEqual(self.a.get("/api/auth/me", headers=h).json()["demo_roles"], [])
        self.assertEqual(len(self.a.get("/api/auth/me", headers=self.headers).json()["demo_roles"]), 4)
