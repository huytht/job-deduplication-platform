"""Exercise HTTP, MongoDB, and R from the Compose web container."""
import csv
import io
import json
import shutil
import os
import secrets
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor
from pymongo import MongoClient
from src.web.auth import hash_password
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


from src.web.app import OUT

BASE = os.getenv("TINIX_TEST_BASE", "http://web:8088")
SECRET_DIR = Path(os.getenv("TINIX_TEST_SECRET_DIR", "/run/tinix-secrets"))
accounts = json.loads((SECRET_DIR / "accounts.json").read_text())
account = next(a for a in accounts if a["user"] == "tinix_admin")
fixture_client = MongoClient("mongodb://mongo:27017", username=account["user"], password=account["password"], authSource="admin")
db = fixture_client.tinix
http = build_opener(HTTPCookieProcessor(CookieJar()))
csrf_token = None
RUN = "tinix-m1-606878"
MERGE = f"{RUN}:3879:3899"
KEEP = f"{RUN}:8783:8785"
CHAIN_A = f"{RUN}:34:4777"
CHAIN_B = f"{RUN}:36:4777"
TESTER = "qa_e2e_" + uuid4().hex[:12]


def request(path, method="GET", payload=None):
    body = json.dumps(payload).encode() if payload else None
    headers = {"Content-Type": "application/json", "Origin": BASE}
    if csrf_token:
        headers["X-CSRF-Token"] = csrf_token
    with http.open(Request(BASE + path, method=method, data=body, headers=headers), timeout=100) as response:
        return response.read()


def api(*args):
    return json.loads(request(*args))


def decide(pair_id, status, canonical=None):
    return api(f"/api/pairs/{pair_id}/decision", "PUT",
               {"status": status, "canonical_id": canonical, "reviewer": TESTER,
                "reason": "Kịch bản kiểm thử trên dữ liệu Tinix"})


def workflow():
    if db.review_decisions.count_documents({}):
        raise RuntimeError("Dùng trạng thái demo trống để chạy kịch bản này.")
    assert "Tinix" in request("/").decode()
    assert RUN in api("/api/runs")
    ov = api("/api/overview")
    assert ov["live"]["auto_clusters_count"] > 0
    assert len(ov.get("figures") or []) == 17
    clusters = api("/api/auto-clusters?limit=5")
    assert isinstance(clusters, list) and clusters
    cdetail = api(f"/api/auto-clusters/{clusters[0]['cluster_id']}")
    assert cdetail.get("canonical_id") is not None and cdetail.get("members")
    assert any(m.get("id") == cdetail["canonical_id"] and m.get("is_canonical") for m in cdetail["members"])
    companies = api("/api/companies?limit=5")
    assert isinstance(companies, list) and companies
    assert request("/api/r-figures/stage3_graph_topology.png").startswith(b"\x89PNG\r\n\x1a\n")
    high = api("/api/pairs/" + MERGE)
    review = api("/api/pairs/" + KEEP)
    assert high["algorithm"] == "high" and high["jaccard"] == 1
    assert review["algorithm"] == "review_needed" and "experience_diff" in review["flags"]
    company = high["jobs"][0]["company_name"]
    assert MERGE in {r["pair_id"] for r in api("/api/pairs?" + urlencode({"company": company, "algorithm": "high"}))}
    prev_publication = db.review_publication.find_one({"_id": "current"})
    created_versions = []
    try:
        baseline = api("/api/publish", "POST")
        created_versions.append(baseline["version"])
        assert baseline["before"] == 606878 and baseline["exact"] == baseline["after"] == 569111
        decide(MERGE, "merged", 3879)
        decide(KEEP, "kept_separate")
        decide(KEEP, "kept_separate")
        assert db.review_decisions.count_documents({"reviewer": TESTER}) == 2
        assert db.review_decisions.find_one({"_id": MERGE})["removed_id"] == 3899
        assert db.review_decisions.find_one({"_id": KEEP})["status"] == "kept_separate"
        candidates = db.duplicate_candidates.find({"_id": {"$nin": [MERGE, KEEP]}, "run_id": {"$ne": RUN},
            "$or": [{"id_low": {"$in": [3879, 3899]}}, {"id_high": {"$in": [3879, 3899]}}]})
        overlap = next(candidates, None)
        if overlap is not None:
            assert api("/api/pairs/" + overlap["_id"])["conflicts"]
            try:
                decide(overlap["_id"], "merged", overlap["id_low"])
            except HTTPError as error:
                assert error.code == 409
            else:
                raise AssertionError("Overlapping merge was accepted")
        current = api("/api/publish", "POST")
        created_versions.append(current["version"])
        assert current["exact"] == 569111 and current["after"] == 569110
        assert current["merged"] == 1 and api("/api/stats") == current
        before = request(f"/api/exports/{baseline['version']}/demo_before_after.png")
        after = request(f"/api/exports/{current['version']}/demo_before_after.png")
        assert after.startswith(b"\x89PNG\r\n\x1a\n") and before != after
        payload = request(f"/api/exports/{current['version']}/before_after.csv")
        changed = [r for r in csv.DictReader(io.StringIO(payload.decode()))
                   if r["exact_count"] != r["after_count"]]
        assert len(changed) == 1 and "citek" in changed[0]["company_key"]
        assert int(changed[0]["exact_count"]) - int(changed[0]["after_count"]) == 1
        # Mandatory same-run transitive-chaining 409 check (two distinct edges sharing endpoint 4777)
        decide(CHAIN_A, "merged", 34)
        chain_detail = api("/api/pairs/" + CHAIN_B)
        assert chain_detail["conflicts"], f"Expected same-run conflict on {CHAIN_B}"
        try:
            decide(CHAIN_B, "merged", 36)
        except HTTPError as error:
            assert error.code == 409
        else:
            raise AssertionError("Same-run transitive overlapping merge was accepted")
        print(f"PASS: {MERGE}, {KEEP}, MongoDB upsert, R PNG and CSV, overlap checked={bool(overlap)}, same_run_409=True")
        print(f"Counts: {current['before']} → {current['exact']} → {current['after']}")
    finally:
        db.review_decisions.delete_many({"reviewer": TESTER})
        if prev_publication is None:
            db.review_publication.delete_one({"_id": "current"})
        else:
            db.review_publication.replace_one({"_id": "current"}, prev_publication, upsert=True)
        for version in created_versions:
            shutil.rmtree(OUT / version, ignore_errors=True)


def main():
    global csrf_token
    if db.review_decisions.count_documents({}):
        raise RuntimeError("Review state is not empty; no test mutations performed.")
    now = datetime.now(timezone.utc)
    password = secrets.token_urlsafe(24)
    inserted = db.app_users.insert_one({"username": TESTER, "display_name": "Kiểm thử đầu-cuối",
        "role": "admin", "active": True, "password_hash": hash_password(password),
        "created_at": now, "updated_at": now, "password_changed_at": now})
    try:
        login = api("/api/auth/login", "POST", {"username": TESTER, "password": password})
        csrf_token = login["csrf_token"]
        workflow()
    finally:
        db.review_decisions.delete_many({"reviewer": TESTER})
        db.app_sessions.delete_many({"user_id": inserted.inserted_id})
        db.app_saved_jobs.delete_many({"user_id": inserted.inserted_id})
        db.app_users.delete_one({"_id": inserted.inserted_id})
        fixture_client.close()


if __name__ == "__main__":
    main()
