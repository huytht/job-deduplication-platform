"""Pure API contract tests with in-memory Mongo-compatible fakes."""

from __future__ import annotations

import re
import json
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from http.cookies import SimpleCookie

from bson import ObjectId
from fastapi import FastAPI

from src.web.auth import AuthService, hash_password, session_token_hash, verify_password
from src.web.product_api import create_product_router


def matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(matches(document, clause) for clause in expected):
                return False
            continue
        actual = document.get(key)
        if isinstance(expected, dict):
            for op, operand in expected.items():
                if op == "$gt" and not (actual is not None and actual > operand):
                    return False
                if op == "$ne" and actual == operand:
                    return False
                if op == "$in" and not (
                    actual in operand or isinstance(actual, list) and any(item in operand for item in actual)
                ):
                    return False
                if op == "$regex":
                    flags = re.IGNORECASE if expected.get("$options") == "i" else 0
                    if not isinstance(actual, str) or re.search(operand, actual, flags) is None:
                        return False
            continue
        if isinstance(actual, list):
            if expected not in actual:
                return False
        elif actual != expected:
            return False
    return True


def project(document: dict[str, Any], projection: dict[str, int] | None) -> dict[str, Any]:
    if not projection:
        return deepcopy(document)
    include = {key for key, value in projection.items() if value}
    if include:
        result = {key: deepcopy(document[key]) for key in include if key in document}
        if projection.get("_id", 1) and "_id" in document:
            result["_id"] = deepcopy(document["_id"])
        return result
    return {key: deepcopy(value) for key, value in document.items() if not projection.get(key) == 0}


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    def sort(self, spec):
        for key, direction in reversed(spec if isinstance(spec, list) else [(spec, 1)]):
            self.rows.sort(key=lambda row: row.get(key), reverse=direction < 0)
        return self

    def limit(self, count):
        self.rows = self.rows[:count]
        return self

    def max_time_ms(self, _milliseconds):
        return self

    def __iter__(self):
        return iter(self.rows)


class FakeCollection:
    def __init__(self, rows: list[dict[str, Any]] | None = None):
        self.rows = [deepcopy(row) for row in (rows or [])]

    def find_one(self, query, projection=None):
        row = next((row for row in self.rows if matches(row, query)), None)
        return project(row, projection) if row is not None else None

    def find(self, query=None, projection=None):
        query = query or {}
        return FakeCursor([project(row, projection) for row in self.rows if matches(row, query)])

    def insert_one(self, document):
        row = deepcopy(document)
        if "_id" not in row:
            row["_id"] = ObjectId()
        if any(existing.get("username") == row.get("username") for existing in self.rows if row.get("username")):
            raise RuntimeError("duplicate username")
        self.rows.append(row)
        return type("InsertResult", (), {"inserted_id": row["_id"]})()

    def update_one(self, query, update, upsert=False):
        row = next((row for row in self.rows if matches(row, query)), None)
        if row is None and upsert:
            row = {key: value for key, value in query.items() if not isinstance(value, dict)}
            row["_id"] = ObjectId()
            self.rows.append(row)
            for key, value in update.get("$setOnInsert", {}).items():
                row[key] = deepcopy(value)
            return type("UpdateResult", (), {"matched_count": 0, "upserted_id": row["_id"]})()
        if row is None:
            return type("UpdateResult", (), {"matched_count": 0, "upserted_id": None})()
        row.update(deepcopy(update.get("$set", {})))
        return type("UpdateResult", (), {"matched_count": 1, "upserted_id": None})()

    def delete_one(self, query):
        before = len(self.rows)
        self.rows[:] = [row for row in self.rows if not matches(row, query)]
        return type("DeleteResult", (), {"deleted_count": before - len(self.rows)})()

    def delete_many(self, query):
        return self.delete_one(query)

    def count_documents(self, query, **_kwargs):
        return sum(matches(row, query) for row in self.rows)

    def distinct(self, field, **_kwargs):
        return list(dict.fromkeys(row.get(field) for row in self.rows if row.get(field) is not None))


class FakeDatabase:
    def __init__(self):
        self.app_users = FakeCollection()
        self.app_sessions = FakeCollection()
        self.app_saved_jobs = FakeCollection()
        self.jobs_raw = FakeCollection()
        self.jobs_clean = FakeCollection()
        self.auto_clusters = FakeCollection()


class ApiResponse:
    def __init__(self, status_code: int, headers: dict[str, str], body: bytes):
        self.status_code = status_code
        self.headers = headers
        self.content = body
        cookie = SimpleCookie()
        cookie.load(headers.get("set-cookie", ""))
        self.cookies = {name: morsel.value for name, morsel in cookie.items()}

    def json(self):
        return json.loads(self.content.decode("utf-8"))


class ApiClient:
    """Small ASGI client using only Python's standard library."""

    def __init__(self, app, scheme="http"):
        self.app = app
        self.scheme = scheme
        self.cookies: dict[str, str] = {}

    def request(self, method, path, *, json_body=None, headers=None, params=None):
        if params:
            path += "?" + urlencode(params)
        request_headers = {key.lower(): value for key, value in (headers or {}).items()}
        request_headers.setdefault("host", "testserver")
        body = b""
        if json_body is not None:
            request_headers.setdefault("content-type", "application/json")
            body = json.dumps(json_body).encode("utf-8")
        if self.cookies and "cookie" not in request_headers:
            request_headers["cookie"] = "; ".join(f"{key}={value}" for key, value in self.cookies.items())
        encoded_headers = [(key.encode("latin-1"), value.encode("latin-1")) for key, value in request_headers.items()]
        path_part, _, query = path.partition("?")
        messages = []
        request_sent = False

        async def receive():
            nonlocal request_sent
            if request_sent:
                return {"type": "http.disconnect"}
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            messages.append(message)

        async def invoke():
            await self.app(
                {
                    "type": "http",
                    "asgi": {"version": "3.0", "spec_version": "2.3"},
                    "http_version": "1.1",
                    "method": method,
                    "scheme": self.scheme,
                    "path": path_part,
                    "raw_path": path_part.encode("ascii"),
                    "root_path": "",
                    "query_string": query.encode("ascii"),
                    "headers": encoded_headers,
                    "server": ("testserver", 443 if self.scheme == "https" else 80),
                    "client": ("testclient", 12345),
                },
                receive,
                send,
            )

        import asyncio

        asyncio.run(invoke())
        start = next(message for message in messages if message["type"] == "http.response.start")
        response_headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in start["headers"]}
        response_body = b"".join(
            message.get("body", b"") for message in messages if message["type"] == "http.response.body"
        )
        response = ApiResponse(start["status"], response_headers, response_body)
        for key, value in start["headers"]:
            if key.lower() == b"set-cookie":
                response.cookies.update({k: v.value for k, v in SimpleCookie(value.decode("latin-1")).items()})
        for name, value in response.cookies.items():
            if value:
                self.cookies[name] = value
            else:
                self.cookies.pop(name, None)
        return response

    def get(self, path, *, params=None, headers=None):
        return self.request("GET", path, params=params, headers=headers)

    def post(self, path, *, json=None, headers=None):
        return self.request("POST", path, json_body=json, headers=headers)

    def put(self, path, *, json=None, headers=None):
        return self.request("PUT", path, json_body=json, headers=headers)

    def patch(self, path, *, json=None, headers=None):
        return self.request("PATCH", path, json_body=json, headers=headers)

    def delete(self, path, *, headers=None):
        return self.request("DELETE", path, headers=headers)


class ProductApiTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDatabase()
        self.user_id = ObjectId()
        self.db.app_users.rows.append(
            {
                "_id": self.user_id,
                "username": "reviewer.one",
                "display_name": "Reviewer One",
                "role": "reviewer",
                "active": True,
                "password_hash": hash_password("Tinix-Review-Password-1"),
            }
        )
        self.auth = AuthService(self.db, proxy_token="proxy-secret")
        app = FastAPI()
        app.include_router(create_product_router(self.db, self.auth, root=Path("/tmp/tinix-product-test-no-filters")))
        self.client = ApiClient(app)

    def login(self, username="reviewer.one", password="Tinix-Review-Password-1"):
        return self.client.post("/api/auth/login", json={"username": username, "password": password})

    def csrf_headers(self, token):
        return {"Origin": "http://testserver", "X-CSRF-Token": token}

    def test_scrypt_hash_is_salted_and_password_bounds_are_enforced(self):
        first = hash_password("Tinix-Review-Password-1")
        second = hash_password("Tinix-Review-Password-1")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("Tinix-Review-Password-1", first))
        self.assertFalse(verify_password("different-password", first))
        self.assertFalse(verify_password("x" * 100000, first))
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_login_me_csrf_and_logout(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "reviewer")
        csrf = response.json()["csrf_token"]
        cookie = response.cookies.get("tinix_session")
        self.assertTrue(cookie)
        self.assertEqual(len(self.db.app_sessions.rows), 1)
        self.assertEqual(self.db.app_sessions.rows[0]["_id"], session_token_hash(cookie))
        self.assertNotIn(cookie, str(self.db.app_sessions.rows[0]))
        self.assertEqual(self.db.app_sessions.rows[0]["csrf_token"], csrf)
        me = self.client.get("/api/auth/me")
        self.assertEqual(me.json()["csrf_token"], csrf)
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 403)
        malformed_csrf = self.client.post(
            "/api/auth/logout",
            headers={"Origin": "http://testserver", "X-CSRF-Token": "ÿ"},
        )
        self.assertEqual(malformed_csrf.status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/auth/logout",
                headers={**self.csrf_headers(csrf), "Origin": "https://attacker.example"},
            ).status_code,
            403,
        )
        logout = self.client.post("/api/auth/logout", headers=self.csrf_headers(csrf))
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(logout.json(), {"ok": True})
        self.assertEqual(self.db.app_sessions.rows, [])
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])

    def test_login_errors_are_generic_and_throttled(self):
        wrong = self.login(password="incorrect-password")
        missing = self.login(username="unknown.user", password="incorrect-password")
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.json(), missing.json())
        for _ in range(8):
            self.login(password="incorrect-password")
        limited = self.login(password="incorrect-password")
        self.assertEqual(limited.status_code, 429)
        self.assertIn("retry-after", {key.lower() for key in limited.headers})

    def test_secure_cookie_requires_valid_gateway_marker(self):
        client = ApiClient(self.client.app, scheme="http")
        marked = client.post(
            "/api/auth/login",
            json={"username": "reviewer.one", "password": "Tinix-Review-Password-1"},
            headers={"X-Tinix-Proxy": "proxy-secret", "X-Forwarded-Proto": "https"},
        )
        self.assertIn("secure", marked.headers["set-cookie"].lower())
        client.cookies.clear()
        spoofed = client.post(
            "/api/auth/login",
            json={"username": "reviewer.one", "password": "Tinix-Review-Password-1"},
            headers={"X-Tinix-Proxy": "wrong", "X-Forwarded-Proto": "https"},
        )
        self.assertNotIn("secure", spoofed.headers["set-cookie"].lower())
        malformed = client.post(
            "/api/auth/login",
            json={"username": "reviewer.one", "password": "Tinix-Review-Password-1"},
            headers={"X-Tinix-Proxy": "ÿ", "X-Forwarded-Proto": "https"},
        )
        self.assertEqual(malformed.status_code, 200)

    def test_job_search_escapes_query_and_pages_by_stable_id(self):
        self.db.jobs_raw.rows.extend(
            [
                {"_id": 10, "id": 10, "job_title": "Python .* developer", "company_name": "A", "salary": "secret?"},
                {"_id": 20, "id": 20, "job_title": "Python engineer", "company_name": "B"},
                {"_id": 30, "id": 30, "job_title": "Other role", "company_name": "C"},
            ]
        )
        literal = self.client.get("/api/jobs", params={"q": ".*", "limit": 1}).json()
        self.assertEqual([row["id"] for row in literal["items"]], [10])
        self.assertEqual(literal["next_cursor"], None)
        first = self.client.get("/api/jobs", params={"q": "Python", "limit": 1}).json()
        second = self.client.get("/api/jobs", params={"q": "Python", "after": first["next_cursor"], "limit": 1}).json()
        self.assertEqual(first["items"][0]["id"], 10)
        self.assertEqual(second["items"][0]["id"], 20)
        self.assertNotIn("salary?", str(first["items"]))
        self.assertNotIn("page_cursors", first)
        self.assertEqual(self.client.get("/api/jobs", params={"after": "bad!"}).status_code, 400)

    def test_job_search_peek_pages_contract_and_bounds(self):
        self.db.jobs_raw.rows.extend(
            [
                {"_id": 101, "id": 101, "job_title": "Data Analyst 1", "company_name": "A"},
                {"_id": 102, "id": 102, "job_title": "Data Analyst 2", "company_name": "A"},
                {"_id": 103, "id": 103, "job_title": "Data Analyst 3", "company_name": "A"},
            ]
        )
        default_res = self.client.get("/api/jobs", params={"q": "Data Analyst", "limit": 1}).json()
        self.assertNotIn("page_cursors", default_res)
        self.assertNotIn("has_more_after_peek", default_res)
        self.assertNotIn("window_count", default_res)

        peeked = self.client.get("/api/jobs", params={"q": "Data Analyst", "limit": 1, "peek_pages": 2}).json()
        self.assertEqual(peeked["page_cursors"], [peeked["next_cursor"]])
        self.assertTrue(peeked["has_more_after_peek"])
        self.assertIsNone(peeked["window_count"])

        last = self.client.get("/api/jobs", params={"q": "Data Analyst", "limit": 3, "peek_pages": 2}).json()
        self.assertEqual(last["page_cursors"], [])
        self.assertFalse(last["has_more_after_peek"])
        self.assertEqual(last["window_count"], 3)

        self.assertEqual(self.client.get("/api/jobs", params={"peek_pages": 9}).status_code, 422)

    def test_saved_jobs_are_idempotent_and_user_scoped(self):
        self.db.jobs_raw.rows.append({"_id": 77, "id": 77, "job_title": "Analyst", "company_name": "A"})
        response = self.login()
        csrf = response.json()["csrf_token"]
        headers = self.csrf_headers(csrf)
        self.assertEqual(self.client.put("/api/saved-jobs/77", headers=headers).json(), {"saved": True})
        self.assertEqual(self.client.put("/api/saved-jobs/77", headers=headers).json(), {"saved": True})
        saved = self.client.get("/api/saved-jobs").json()
        self.assertEqual(saved["total"], 1)
        self.assertEqual(saved["items"][0]["id"], 77)
        self.assertEqual(len(self.db.app_saved_jobs.rows), 1)
        self.db.app_users.rows.append(
            {
                "_id": ObjectId(),
                "username": "viewer.two",
                "display_name": "Viewer Two",
                "role": "viewer",
                "active": True,
                "password_hash": hash_password("Tinix-Viewer-Password-2"),
            }
        )
        other = ApiClient(self.client.app)
        other_login = other.post(
            "/api/auth/login",
            json={"username": "viewer.two", "password": "Tinix-Viewer-Password-2"},
        )
        self.assertEqual(other_login.status_code, 200)
        self.assertEqual(other.get("/api/saved-jobs").json(), {"items": [], "total": 0})

    def test_job_detail_uses_source_allowlist_and_marks_partial_cluster_lookup(self):
        self.db.jobs_raw.rows.append(
            {
                "_id": 88,
                "id": 88,
                "job_title": "Data Engineer",
                "company_name": "A",
                "source_revision": "internal-rev",
                "unexpected_secret": "never serialize",
            }
        )
        self.db.jobs_clean.rows.append({"_id": 88, "exact_canonical_id": 88})
        self.db.auto_clusters.rows.append(
            {"_id": "auto:88", "member_ids": [88], "canonical_id": 88, "cluster_size": 3}
        )
        response = self.client.get("/api/jobs/88")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["exact_canonical_id"], 88)
        self.assertEqual(body["clusters"][0], {"cluster_id": "auto:88", "canonical_id": 88, "cluster_size": 3})
        self.assertEqual(body["cluster_lookup_scope"], "published_subset")
        self.assertNotIn("source_revision", body["job"])
        self.assertNotIn("unexpected_secret", str(body))

    def test_admin_endpoint_requires_admin_and_admin_list_never_returns_hash(self):
        self.login()
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        admin_id = ObjectId()
        self.db.app_users.rows.append(
            {
                "_id": admin_id,
                "username": "admin.one",
                "display_name": "Admin One",
                "role": "admin",
                "active": True,
                "password_hash": hash_password("Tinix-Admin-Password-1"),
            }
        )
        self.client.cookies.clear()
        response = self.login("admin.one", "Tinix-Admin-Password-1")
        self.assertEqual(response.status_code, 200)
        rows = self.client.get("/api/admin/users").json()["items"]
        self.assertEqual({row["role"] for row in rows}, {"reviewer", "admin"})
        self.assertNotIn("password_hash", str(rows))
        admin_user = next(row for row in self.db.app_users.rows if row["username"] == "admin.one")
        csrf = response.json()["csrf_token"]
        last_admin = self.client.patch(
            f"/api/admin/users/{admin_user['_id']}",
            json={"active": False},
            headers=self.csrf_headers(csrf),
        )
        self.assertEqual(last_admin.status_code, 409)
        self.assertTrue(admin_user["active"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
