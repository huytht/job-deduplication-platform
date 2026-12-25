"""Tests for user dashboard historical insights aggregate and personal overview APIs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.parse import urlsplit

from bson import ObjectId
from fastapi import FastAPI

from src.web import public_gateway, response_cache
from src.web.auth import AuthService
from src.web.industry_labels import grouped_industries, industry_key
from src.web.job_filter_fields import PARSER_POLICY_VERSION
from src.web.submissions import create_submission_router
from src.web.user_insights import UserInsightsStore, create_user_insights_router

ROOT = Path(__file__).resolve().parents[1] if ("__file__" in globals() and not __file__.startswith("<")) else Path.cwd()


class _FakeResult:
    def __init__(self, items):
        self._items = list(items)

    def sort(self, key_or_list, direction=None):
        if isinstance(key_or_list, str):
            rev = direction == -1
            self._items.sort(key=lambda r: r.get(key_or_list) or "", reverse=rev)
        else:
            for field, order in reversed(key_or_list):
                self._items.sort(key=lambda r, f=field: str(r.get(f) or ""), reverse=(order == -1))
        return self

    def limit(self, n):
        self._items = self._items[:n]
        return self

    def max_time_ms(self, _ms):
        return self

    def __iter__(self):
        return iter(self._items)


class _FakeCollection:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def _match(self, row, query):
        for k, v in query.items():
            if k == "$and":
                if not all(self._match(row, q) for q in v):
                    return False
                continue
            val = row.get(k)
            if isinstance(v, dict):
                if "$in" in v and val not in v["$in"]:
                    return False
                if "$gt" in v and not (val is not None and val > v["$gt"]):
                    return False
                if "$nin" in v and val in v["$nin"]:
                    return False
            elif val != v:
                return False
        return True

    def _project(self, row, proj):
        if not proj:
            return dict(row)
        out = {}
        if proj.get("_id", 1):
            out["_id"] = row.get("_id")
        for k, inc in proj.items():
            if k == "_id" or not inc:
                continue
            if "." in k:
                head, tail = k.split(".", 1)
                if isinstance(row.get(head), dict) and tail in row[head]:
                    out.setdefault(head, {})[tail] = row[head][tail]
            elif k in row:
                out[k] = row[k]
        return out

    def find(self, query, proj=None):
        return _FakeResult([self._project(r, proj) for r in self.rows if self._match(r, query)])

    def find_one(self, query, proj=None):
        for r in self.rows:
            if self._match(r, query):
                return self._project(r, proj)
        return None

    def count_documents(self, query, maxTimeMS=None):
        return sum(1 for r in self.rows if self._match(r, query))


class _FakeAuth(AuthService):
    def __init__(self, user_map):
        self._user_map = user_map
        self.db = None

    def resolve_session(self, request):
        token = request.headers.get("x-test-user")
        return self._user_map.get(token)


class _FakeDB:
    def __init__(self, submissions, saved, raw_jobs):
        self.job_submissions = _FakeCollection(submissions)
        self.app_saved_jobs = _FakeCollection(saved)
        self.jobs_raw = _FakeCollection(raw_jobs)


def _write_fake_root(tmp: Path, index_run="idx1", filter_run="flt1", insights_run="ins1", policy=PARSER_POLICY_VERSION, rows=606878):
    (tmp / "outputs/search_index").mkdir(parents=True, exist_ok=True)
    (tmp / "outputs/product_job_filters").mkdir(parents=True, exist_ok=True)
    ins_dir = tmp / "outputs/user_insights/runs" / insights_run
    ins_dir.mkdir(parents=True, exist_ok=True)
    (tmp / "outputs/search_index/current.json").write_text(json.dumps({"run_id": index_run}))
    (tmp / "outputs/product_job_filters/current.json").write_text(json.dumps({"run_id": filter_run}))
    (tmp / "outputs/user_insights/current.json").write_text(json.dumps({"run_id": insights_run}))
    (ins_dir / "manifest.json").write_text(json.dumps({
        "version": 1,
        "run_id": insights_run,
        "index_run": index_run,
        "filter_run": filter_run,
        "parser_policy_version": policy,
        "rows": rows,
    }))
    (ins_dir / "insights.json").write_text(json.dumps({
        "version": 1,
        "index_run": index_run,
        "filter_run": filter_run,
        "parser_policy_version": policy,
        "created_at": "2026-12-24T00:00:00+00:00",
        "available_years": [2025, 2026],
        "year_series": {"scope": "historical_all_years", "overlapping": False, "denominator": rows, "items": []},
        "scopes": {
            "all": {"totals": {"jobs": rows}, "industry": {}, "salary": {}, "experience": {}, "education": {}},
            "2026": {"totals": {"jobs": 100}, "industry": {}, "salary": {}, "experience": {}, "education": {}},
        },
    }))


class _AsgiResponse:
    def __init__(self, status: int, headers: list[tuple[bytes, bytes]], body: bytes):
        self.status_code = status
        self.headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in headers}
        self._body = body

    def json(self):
        return json.loads(self._body.decode("utf-8"))


class _AsgiClient:
    def __init__(self, app):
        self.app = app

    def get(self, path: str, headers: dict[str, str] | None = None) -> _AsgiResponse:
        parts = urlsplit(path)
        hdrs = [(b"host", b"testserver")] + [(k.lower().encode("latin1"), v.encode("latin1")) for k, v in (headers or {}).items()]
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": parts.path,
            "raw_path": parts.path.encode("latin1"),
            "query_string": parts.query.encode("latin1"),
            "headers": hdrs,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
        status = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        chunks: list[bytes] = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            nonlocal status, resp_headers
            if msg["type"] == "http.response.start":
                status = msg["status"]
                resp_headers = list(msg.get("headers", []))
            elif msg["type"] == "http.response.body":
                chunks.append(msg.get("body", b""))

        asyncio.run(self.app(scope, receive, send))
        return _AsgiResponse(status, resp_headers, b"".join(chunks))


class UserInsightsUnitTests(unittest.TestCase):
    def test_snapshot_validation_and_error_codes(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _write_fake_root(tmp)
            app = FastAPI()
            app.include_router(create_user_insights_router(_FakeDB([], [], []), _FakeAuth({}), tmp))
            client = _AsgiClient(app)

            self.assertEqual(client.get("/api/jobs-insights").status_code, 200)
            self.assertEqual(client.get("/api/jobs-insights?year=2026").json()["totals"]["jobs"], 100)
            self.assertEqual(client.get("/api/jobs-insights?year=1999").status_code, 422)

            # Stale index_run must fail closed with 503
            (tmp / "outputs/search_index/current.json").write_text(json.dumps({"run_id": "idx_other"}))
            self.assertEqual(client.get("/api/jobs-insights").status_code, 503)

            # Invalid pointer traversal rejected
            (tmp / "outputs/user_insights/current.json").write_text(json.dumps({"run_id": "../evil"}))
            with self.assertRaises(FileNotFoundError):
                UserInsightsStore(tmp).load()

    def test_overview_auth_isolation_and_status_filter(self):
        uid_a, uid_b = ObjectId(), ObjectId()
        user_a = {"_id": uid_a, "username": "user_a", "display_name": "A", "role": "viewer", "active": True}
        user_b = {"_id": uid_b, "username": "user_b", "display_name": "B", "role": "viewer", "active": True}
        t1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
        subs = [
            {
                "_id": "s1", "owner_id": uid_a, "owner_username": "user_a", "status": "draft", "version": 1,
                "content": {"job_title": "Tin nháp A", "company_name": "Cty A"},
                "created_at": t1, "updated_at": t1,
                "timeline": [{"action": "create", "actor": "user_a", "at": t1, "reason": ""}],
            },
            {
                "_id": "s2", "owner_id": uid_a, "owner_username": "user_a", "status": "needs_changes", "version": 3,
                "content": {"job_title": "Tin cần sửa A", "company_name": "Cty A"},
                "created_at": t1, "updated_at": t2,
                "timeline": [
                    {"action": "submit", "actor": "user_a", "at": t1, "reason": ""},
                    {"action": "request_changes", "actor": "reviewer", "at": t2, "reason": "Bổ sung mô tả"},
                ],
            },
            {
                "_id": "s3", "owner_id": uid_b, "owner_username": "user_b", "status": "published", "version": 4,
                "content": {"job_title": "Tin bí mật B", "company_name": "Cty B"},
                "created_at": t2, "updated_at": t2,
                "timeline": [{"action": "publish", "actor": "publisher", "at": t2, "reason": "OK"}],
            },
        ]
        saved = [
            {"user_id": uid_a, "job_id": 10, "saved_at": t2},
            {"user_id": uid_b, "job_id": 20, "saved_at": t2},
        ]
        raw_jobs = [
            {"_id": 10, "id": 10, "job_title": "Java A", "company_name": "Cty 10", "year": 2026},
            {"_id": 20, "id": 20, "job_title": "Python B", "company_name": "Cty 20", "year": 2026},
        ]
        fake_db = _FakeDB(subs, saved, raw_jobs)
        fake_auth = _FakeAuth({"a": user_a, "b": user_b})
        app = FastAPI()
        app.include_router(create_user_insights_router(fake_db, fake_auth, ROOT))
        app.include_router(create_submission_router(fake_db, fake_auth))
        client = _AsgiClient(app)

        self.assertEqual(client.get("/api/me/overview").status_code, 401)
        res_a = client.get("/api/me/overview", headers={"x-test-user": "a"})
        self.assertEqual(res_a.status_code, 200)
        self.assertEqual(res_a.headers.get("cache-control"), "no-store")
        body_a = res_a.json()
        self.assertNotIn("owner_id", json.dumps(body_a))
        self.assertNotIn("Tin bí mật B", json.dumps(body_a))
        self.assertEqual(body_a["kpis"]["saved_total"], 1)
        self.assertEqual(body_a["kpis"]["submissions_total"], 2)
        self.assertEqual(sum(body_a["submissions_by_status"].values()), 2)
        self.assertEqual(body_a["action_items_total"], 2)
        self.assertEqual(body_a["action_items"][0]["id"], "s2")
        self.assertEqual(body_a["action_items"][0]["reason"], "Bổ sung mô tả")
        self.assertEqual([j["id"] for j in body_a["recent_saved"]], [10])
        self.assertEqual(body_a["recent_activity"][0]["submission_id"], "s2")

        res_b = client.get("/api/me/overview", headers={"x-test-user": "b"}).json()
        self.assertEqual(res_b["kpis"]["published"], 1)
        self.assertEqual(res_b["kpis"]["submissions_total"], 1)
        self.assertEqual([j["id"] for j in res_b["recent_saved"]], [20])

        # Status filter on /api/submissions stays strictly scoped to owner
        draft_only = client.get("/api/submissions?status=draft", headers={"x-test-user": "a"}).json()
        self.assertEqual([x["id"] for x in draft_only["items"]], ["s1"])
        pub_a = client.get("/api/submissions?status=published", headers={"x-test-user": "a"}).json()
        self.assertEqual(pub_a["items"], [])
        self.assertEqual(client.get("/api/submissions?status=invalid", headers={"x-test-user": "a"}).status_code, 422)

    def test_cache_and_gateway_routes(self):
        self.assertIsNotNone(response_cache.PATHS.fullmatch("/api/jobs-insights"))
        self.assertIsNone(response_cache.PATHS.fullmatch("/api/me/overview"))
        for path in (
            "/api/jobs-insights",
            "/api/me/overview",
            "/static/dashboard.js",
            "/static/dashboard.css",
            "/static/favicon.svg",
            "/static/favicon-32x32.png",
            "/static/apple-touch-icon.png",
        ):
            self.assertIsNotNone(public_gateway.READ_PATH.fullmatch(path), f"Gateway blocked {path}")


class UserInsightsLiveSnapshotTests(unittest.TestCase):
    def test_live_snapshot_parity_with_sidecars(self):
        store = UserInsightsStore(ROOT)
        payload, run_id = store.load()
        self.assertTrue(run_id)
        s_run = payload["index_run"]
        f_run = payload["filter_run"]

        sconn = sqlite3.connect((ROOT / "outputs/search_index/runs" / s_run / "search.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        fconn = sqlite3.connect((ROOT / "outputs/product_job_filters/runs" / f_run / "filters.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            raw_ind = dict(sconn.execute("SELECT value, count FROM facets WHERE field='job_industry'"))
            expected_years = {int(y): int(c) for y, c in sconn.execute("SELECT year, COUNT(*) FROM jobs GROUP BY year")}
            expected_members = {
                (str(f), str(b)): int(c)
                for f, b, c in fconn.execute("SELECT field, band, COUNT(DISTINCT job_id) FROM members GROUP BY field, band")
            }
        finally:
            sconn.close()
            fconn.close()

        allowed_raw = json.loads((ROOT / "outputs/product/job_filters.json").read_text())["industries"]
        _, allowed_counts = grouped_industries(allowed_raw, raw_ind)
        allowed_by_key = {industry_key(k): v for k, v in allowed_counts.items()}

        # Global year series sum == 606878 and matches search.sqlite3
        ys = payload["year_series"]
        self.assertEqual(sum(it["count"] for it in ys["items"]), 606878)
        self.assertEqual({it["year"]: it["count"] for it in ys["items"]}, expected_years)

        # Every scope satisfies exact sum identities
        for scope_key, sc in payload["scopes"].items():
            total = sc["totals"]["jobs"]
            ind = sc["industry"]
            self.assertEqual(sum(r["count"] for r in ind["top"]) + ind["other"]["count"] + ind["missing_count"], total, scope_key)
            self.assertEqual(sum(c["count"] for c in sc["salary"]["coverage"]), total, scope_key)
            self.assertEqual(sc["experience"]["eligible_denominator"] + sc["experience"]["unknown"]["count"], total, scope_key)
            self.assertEqual(sum(e["count"] for e in sc["education"]["items"]) + sc["education"]["missing_count"], total, scope_key)

        # Global parity against filters.sqlite3
        sc_all = payload["scopes"]["all"]
        for b in sc_all["salary"]["bands"]:
            self.assertEqual(b["count"], expected_members[("salary_band", b["key"])], b["key"])
        for c in sc_all["salary"]["coverage"]:
            if c["key"] in ("negotiable", "unknown"):
                self.assertEqual(c["count"], expected_members[("salary_band", c["key"])], c["key"])
        for b in sc_all["experience"]["bands"]:
            self.assertEqual(b["count"], expected_members.get(("experience_band", b["key"]), 0), b["key"])
        self.assertEqual(sc_all["experience"]["unknown"]["count"], expected_members[("experience_band", "unknown")])
        for e in sc_all["education"]["items"]:
            self.assertEqual(e["count"], expected_members[("education", e["key"])], e["key"])
        for row in sc_all["industry"]["top"]:
            if row["filterable"]:
                self.assertEqual(row["count"], allowed_by_key[row["key"]], row["label"])


if __name__ == "__main__":
    unittest.main()
