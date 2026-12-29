"""Local Tinix automated deduplication & statistical analytics API backed by MongoDB and R outputs."""
import csv
import os
import re
import subprocess
from contextlib import asynccontextmanager
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from anyio.to_thread import current_default_thread_limiter
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pymongo import MongoClient
from src.web.auth import AuthService
from src.web.demo_workspace import WorkspaceDB, WorkspaceMiddleware
import asyncio
from contextlib import suppress
from src.web.product_api import create_product_router
from src.web.submissions import create_submission_router
from src.web.user_insights import create_user_insights_router
from src.web.response_cache import ResponseCache

ROOT = Path(__file__).resolve().parents[2]
WEB = Path(__file__).resolve().parent
DEFAULT_RUN = "tinix-m1-606878"
OUT = ROOT / "outputs" / "web"
R_TABLES = ROOT / "outputs" / "r_tables"
R_FIGURES = ROOT / "outputs" / "r_figures"
BENCHMARKS = ROOT / "outputs" / "benchmarks"
CANDIDATE_SOURCES = ("minhash_lsh", "minhash_lsh_validation")
ALLOWED_R_FIGURES = (
    "benchmark_pair_funnel.png",
    "benchmark_algorithm_time.png",
    "benchmark_oversized_buckets.png",
    "benchmark_mongodb_io.png",
    "benchmark_resource_usage.png",
    "exact_cluster_size_distribution.png",
    "perturbation_eval_comparison.png",
    "skew_lorenz_curve.png",
    "demand_inflation_bias.png",
    "rule_attribution_breakdown.png",
    "stage2_method_threshold_curve.png",
    "stage2_scaling_law.png",
    "stage3_ml_triage_and_importance.png",
    "stage3_graph_topology.png",
    "stage3_glm_forest_plot.png",
    "stage3_company_archetypes.png",
    "stage3_macro_before_after.png",
)

db = MongoClient(
    os.getenv("MONGO_URI", "mongodb://127.0.0.1:27018"),
    serverSelectionTimeoutMS=5000,
).tinix


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if isinstance(db, WorkspaceDB):
        await asyncio.to_thread(db.initialize)
        task = asyncio.create_task(db.sweep())
    try:
        async with thread_limit():
            yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


@asynccontextmanager
async def thread_limit():
    # On small servers cap concurrent synchronous handlers, including SQLite
    # reads, so requests queue before their database time budgets begin.
    limit = os.getenv("TINIX_WEB_THREADS")
    if limit is None:
        yield
        return
    limiter = current_default_thread_limiter()
    previous = limiter.total_tokens
    limiter.total_tokens = int(limit)
    try:
        yield
    finally:
        limiter.total_tokens = previous


app = FastAPI(title="Phát hiện và hợp nhất tin tuyển dụng trùng lặp trên dữ liệu Tinix bằng PySpark",
              lifespan=lifespan)
app.add_middleware(ResponseCache)
app.mount("/static", StaticFiles(directory=WEB / "static", check_dir=False), name="static")
if os.getenv("CAREER_DEMO_HOST"):
    lab = MongoClient(os.environ["CAREER_DEMO_URI"], serverSelectionTimeoutMS=5000).career_demo
    db = WorkspaceDB(db, lab)
    app.state.workspaces = db
    app.add_middleware(WorkspaceMiddleware, db=db)
auth_service = AuthService(db)
app.state.demo_auth = auth_service
app.include_router(create_product_router(db, auth_service, ROOT))
app.include_router(create_submission_router(db, auth_service))
app.include_router(create_user_insights_router(db, auth_service, ROOT))
# One local worker serializes decision changes and publishing.
write_lock = Lock()
browser_fields = {
    field: 1
    for field in (
        "id",
        "company_name",
        "year",
        "job_industry",
        "job_title",
        "location",
        "experience_level",
        "salary",
        "job_description",
        "requirements",
        "benefits",
        "education_level",
    )
}
browser_fields["_id"] = 0


class Decision(BaseModel):
    status: Literal["merged", "kept_separate", "uncertain"]
    canonical_id: int | None = None
    reviewer: str | None = Field(default=None, max_length=100)
    reason: str = Field(min_length=1, max_length=500)


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@app.get("/")
def index():
    product = WEB / "static" / "product.html"
    return FileResponse(product if product.is_file() else WEB / "static" / "index.html")


@app.get("/app")
def user_workspace(request: Request):
    if not auth_service.resolve_session(request):
        return RedirectResponse("/?login=1&next=/app", status_code=303)
    return FileResponse(WEB / "static" / "product.html")


@app.get("/admin")
def staff_workspace(request: Request):
    user = auth_service.resolve_session(request)
    if not user:
        return RedirectResponse("/?login=1&next=/admin", status_code=303)
    if user["role"] not in ("reviewer", "publisher", "admin"):
        raise HTTPException(403, "Tài khoản không có quyền vào trang quản trị.")
    return FileResponse(WEB / "static" / "product.html")


@app.get("/research")
def research(user: dict = Depends(auth_service.require_authenticated)):
    return FileResponse(WEB / "static" / "index.html")


def candidate(pair_id):
    row = db.duplicate_candidates.find_one({"_id": pair_id})
    if row is None:
        raise HTTPException(404, "Không tìm thấy cặp tin.")
    return row


def related_merges(row):
    return list(
        db.review_decisions.find(
            {
                "_id": {"$ne": row["_id"]},
                "status": "merged",
                "member_ids": {"$in": [row["id_low"], row["id_high"]]},
            },
            {"canonical_id": 1, "removed_id": 1},
        )
    )


@app.get("/api/overview")
def overview():
    cand_counts = {"high": 0, "review_needed": 0}
    for doc in db.duplicate_candidates.aggregate(
        [
            {"$match": {"run_id": DEFAULT_RUN, "candidate_source": {"$in": list(CANDIDATE_SOURCES)}}},
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        ]
    ):
        key = doc.get("_id")
        if key:
            cand_counts[key] = int(doc["count"])
    cand_counts["total"] = sum(cand_counts.values())

    dec_counts = {"merged": 0, "kept_separate": 0, "uncertain": 0}
    for doc in db.review_decisions.aggregate(
        [{"$match": {"run_id": DEFAULT_RUN}}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    ):
        key = doc.get("_id")
        if key in dec_counts:
            dec_counts[key] = int(doc["count"])
    dec_counts["total"] = sum(dec_counts.values())

    auto_summary_docs = list(
        db.auto_clusters.aggregate(
            [
                {
                    "$group": {
                        "_id": None,
                        "stored_clusters": {"$sum": 1},
                        "guarded_clusters": {"$sum": {"$cond": ["$chain_guarded", 1, 0]}},
                        "it_clusters": {"$sum": {"$cond": ["$has_it", 1, 0]}},
                        "max_cluster_size": {"$max": "$cluster_size"},
                    }
                }
            ]
        )
    )
    auto_summary = (
        {
            "stored_clusters": int(auto_summary_docs[0].get("stored_clusters") or 0),
            "guarded_clusters": int(auto_summary_docs[0].get("guarded_clusters") or 0),
            "it_clusters": int(auto_summary_docs[0].get("it_clusters") or 0),
            "max_cluster_size": int(auto_summary_docs[0].get("max_cluster_size") or 0),
        }
        if auto_summary_docs
        else {"stored_clusters": 0, "guarded_clusters": 0, "it_clusters": 0, "max_cluster_size": 0}
    )

    return {
        "project": {
            "title": "Phát hiện và hợp nhất tin tuyển dụng trùng lặp trên dữ liệu Tinix bằng PySpark",
            "course": "Xử lý dữ liệu lớn",
            "stack": [
                "MongoDB 7.0.28",
                "PySpark 3.5.8 & MLlib",
                "MongoDB Spark Connector 10.7.0",
                "R 4.4.3",
                "FastAPI",
            ],
            "default_run": DEFAULT_RUN,
            "demo_cases": [
                {
                    "pair_id": f"{DEFAULT_RUN}:3879:3899",
                    "label": "Ca 1 · Đảo thứ tự đoạn mô tả",
                    "company": "CITEK ISD",
                    "summary": ".NET Backend TP.HCM · 1 năm kinh nghiệm · nội dung tương đồng nhưng đổi thứ tự mục",
                    "algorithm": "high",
                    "jaccard": 1.0,
                    "suggested_action": "Gộp (giữ #3879)",
                },
                {
                    "pair_id": f"{DEFAULT_RUN}:8783:8785",
                    "label": "Ca 2 · Khác số năm kinh nghiệm",
                    "company": "LYNKID",
                    "summary": ".NET Hà Nội · 3 năm vs 5 năm kinh nghiệm · luật thuộc tính chặn gộp tự động",
                    "algorithm": "review_needed",
                    "jaccard": 0.996,
                    "suggested_action": "Giữ riêng",
                },
            ],
        },
        "live": {
            "raw_jobs": db.jobs_raw.estimated_document_count(),
            "candidates_by_status": cand_counts,
            "decisions_by_status": dec_counts,
            "auto_clusters_count": db.auto_clusters.estimated_document_count(),
            "company_analytics_count": db.company_analytics.estimated_document_count(),
            "auto_summary": auto_summary,
            "publication": db.review_publication.find_one({"_id": "current"}, {"_id": 0}),
        },
        "tables": {
            "bootstrap": _read_csv_rows(R_TABLES / "exact_duplicate_rate_cluster_bootstrap.csv"),
            "cluster_summary": _read_csv_rows(R_TABLES / "exact_cluster_summary.csv"),
            "rate_by_year": _read_csv_rows(R_TABLES / "duplicate_rate_by_year.csv"),
            "scaling_summary": _read_csv_rows(R_TABLES / "benchmark_scaling_summary.csv"),
            "scaling_times": _read_csv_rows(R_TABLES / "benchmark_scaling_method_times.csv"),
            "perturbation_methods": _read_csv_rows(R_TABLES / "perturbation_method_comparison.csv"),
            "perturbation_scenarios": _read_csv_rows(R_TABLES / "perturbation_scenario_breakdown.csv"),
            "skew_lorenz": _read_csv_rows(R_TABLES / "skew_lorenz_gini_summary.csv"),
            "hypothesis_tests": _read_csv_rows(R_TABLES / "statistical_hypothesis_tests.csv"),
            "mcnemar_tests": _read_csv_rows(R_TABLES / "mcnemar_perturbation_tests.csv"),
            "demand_rank_corr": _read_csv_rows(R_TABLES / "demand_rank_correlation.csv"),
            "rule_attribution": _read_csv_rows(R_TABLES / "rule_attribution_summary.csv"),
            "stage2_methods": _read_csv_rows(R_TABLES / "stage2_method_comparison.csv"),
            "stage2_scaling": _read_csv_rows(R_TABLES / "stage2_scaling_5points.csv"),
            "stage2_regression": _read_csv_rows(R_TABLES / "stage2_scaling_regression.csv"),
            "stage3_ml_summary": _read_csv_rows(R_TABLES / "stage3_ml_summary.csv"),
            "stage3_ml_importance": _read_csv_rows(BENCHMARKS / "stage3_ml_feature_importance.csv"),
            "stage3_ml_triage": _read_csv_rows(BENCHMARKS / "stage3_ml_triage_real.csv"),
            "stage3_graph_topology": _read_csv_rows(R_TABLES / "stage3_graph_topology.csv"),
            "stage3_glm_fit": _read_csv_rows(R_TABLES / "stage3_glm_fit.csv"),
            "stage3_glm_or": _read_csv_rows(R_TABLES / "stage3_glm_odds_ratios.csv"),
            "stage3_archetypes": _read_csv_rows(R_TABLES / "stage3_company_archetypes.csv"),
            "stage3_macro": _read_csv_rows(R_TABLES / "stage3_macro_distortion.csv"),
        },
        "figures": [name for name in ALLOWED_R_FIGURES if (R_FIGURES / name).is_file()],
    }


def _has_meaningful_text(val: object) -> bool:
    if val is None:
        return False
    text = str(val).strip().lower()
    return bool(text) and text not in ("none", "null", "n/a", "chưa cập nhật", "không")


@app.get("/api/auto-clusters")
def auto_clusters(
    company: str = "",
    cluster_type: Literal["all", "graph_near", "graph_and_exact", "exact_only"] = "all",
    has_it: bool = False,
    chain_guarded: bool = False,
    min_size: int = Query(default=2, ge=2, le=500),
    limit: int = Query(default=80, ge=1, le=200),
):
    filt: dict[str, object] = {"cluster_size": {"$gte": min_size}}
    if cluster_type != "all":
        filt["cluster_type"] = cluster_type
    if has_it:
        filt["has_it"] = True
    if chain_guarded:
        filt["chain_guarded"] = True
    if company.strip():
        filt["company_key"] = {"$regex": re.escape(company.strip()), "$options": "i"}

    cursor = (
        db.auto_clusters.find(
            filt,
            {
                "cluster_type": 1,
                "company_key": 1,
                "year": 1,
                "job_industry": 1,
                "has_it": 1,
                "location_norm": 1,
                "experience_norm": 1,
                "cluster_size": 1,
                "n_exact_collapsed": 1,
                "n_near_collapsed": 1,
                "edge_density": 1,
                "mean_jaccard": 1,
                "chain_guarded": 1,
                "canonical_id": 1,
                "canonical_title": 1,
                "completeness_score": 1,
            },
        )
        .sort([("cluster_size", -1), ("_id", 1)])
        .limit(limit)
    )
    return [
        {
            "cluster_id": doc["_id"],
            "cluster_type": doc.get("cluster_type", "exact_only"),
            "company_key": doc.get("company_key", "(không rõ)"),
            "year": doc.get("year"),
            "job_industry": doc.get("job_industry", "(không rõ)"),
            "has_it": bool(doc.get("has_it", False)),
            "location_norm": doc.get("location_norm", "(không rõ)"),
            "experience_norm": doc.get("experience_norm", "(không rõ)"),
            "cluster_size": int(doc.get("cluster_size", 0)),
            "n_removed": max(0, int(doc.get("cluster_size", 1)) - 1),
            "n_exact_collapsed": int(doc.get("n_exact_collapsed", 0)),
            "n_near_collapsed": int(doc.get("n_near_collapsed", 0)),
            "edge_density": float(doc.get("edge_density", 1.0)),
            "mean_jaccard": float(doc.get("mean_jaccard", 1.0)),
            "chain_guarded": bool(doc.get("chain_guarded", False)),
            "canonical_id": int(doc.get("canonical_id", 0)),
            "canonical_title": doc.get("canonical_title", ""),
            "completeness_score": float(doc.get("completeness_score", 0.0)),
        }
        for doc in cursor
    ]


@app.get("/api/auto-clusters/{cluster_id}")
def auto_cluster_detail(cluster_id: str):
    doc = db.auto_clusters.find_one({"_id": cluster_id})
    if doc is None:
        raise HTTPException(404, "Không tìm thấy cụm hợp nhất tự động.")

    canon_id = int(doc["canonical_id"])
    raw_member_ids = [int(mid) for mid in (doc.get("member_ids") or [])]
    fetch_ids = list(dict.fromkeys([canon_id, *raw_member_ids]))[:26]

    raw_map = {
        int(r["id"]): r
        for r in db.jobs_raw.find({"_id": {"$in": fetch_ids}}, browser_fields)
    }
    clean_map = {
        int(r["_id"]): r
        for r in db.jobs_clean.find(
            {"_id": {"$in": fetch_ids}},
            {"exact_canonical_id": 1, "location_norm": 1, "experience_norm": 1, "quality_flags": 1},
        )
    }

    members = []
    for mid in fetch_ids:
        raw = raw_map.get(mid)
        clean = clean_map.get(mid, {})
        if raw is None:
            continue
        dlen = len((raw.get("job_description") or "").strip())
        rlen = len((raw.get("requirements") or "").strip())
        exp_norm = clean.get("experience_norm")
        filled_count = sum(
            [
                int(_has_meaningful_text(raw.get("salary"))),
                int(bool((raw.get("requirements") or "").strip())),
                int(_has_meaningful_text(raw.get("benefits"))),
                int(_has_meaningful_text(raw.get("education_level"))),
                int(bool(clean.get("location_norm"))),
                int(bool(exp_norm and exp_norm != "unresolved")),
            ]
        )
        members.append(
            {
                **raw,
                "id": mid,
                "is_canonical": mid == canon_id,
                "exact_canonical_id": clean.get("exact_canonical_id"),
                "location_norm": clean.get("location_norm"),
                "experience_norm": exp_norm,
                "desc_len": dlen,
                "req_len": rlen,
                "filled_fields": filled_count,
            }
        )

    members.sort(key=lambda m: (not m["is_canonical"], -m["filled_fields"], m["id"]))
    cluster_size = int(doc.get("cluster_size", len(members)))
    return {
        "cluster_id": doc["_id"],
        "cluster_type": doc.get("cluster_type", "exact_only"),
        "company_key": doc.get("company_key", "(không rõ)"),
        "year": doc.get("year"),
        "job_industry": doc.get("job_industry", "(không rõ)"),
        "has_it": bool(doc.get("has_it", False)),
        "cluster_size": cluster_size,
        "n_removed": max(0, cluster_size - 1),
        "n_exact_collapsed": int(doc.get("n_exact_collapsed", 0)),
        "n_near_collapsed": int(doc.get("n_near_collapsed", 0)),
        "edge_density": float(doc.get("edge_density", 1.0)),
        "mean_jaccard": float(doc.get("mean_jaccard", 1.0)),
        "chain_guarded": bool(doc.get("chain_guarded", False)),
        "canonical_id": canon_id,
        "completeness_score": float(doc.get("completeness_score", 0.0)),
        "members": members,
        "truncated_count": max(0, cluster_size - len(members)),
    }


@app.get("/api/companies")
def companies(
    q: str = "",
    agency_only: bool = False,
    sort: Literal["n_raw", "total_dup_rate", "n_removed"] = "n_raw",
    limit: int = Query(default=50, ge=1, le=200),
):
    filt: dict[str, object] = {}
    if agency_only:
        filt["is_agency"] = 1
    if q.strip():
        filt["bootstrap_company"] = {"$regex": re.escape(q.strip()), "$options": "i"}

    rows = list(db.company_analytics.find(filt, {"_id": 0}))
    for row in rows:
        row["n_removed"] = max(0, int(row.get("n_raw", 0)) - int(row.get("n_auto_final", 0)))
    rows.sort(
        key=lambda r: (float(r.get(sort, 0)), int(r.get("n_raw", 0))),
        reverse=True,
    )
    return rows[:limit]


@app.get("/api/r-figures/{filename}")
def r_figure(filename: str):
    path = R_FIGURES / filename
    if filename not in ALLOWED_R_FIGURES or not path.is_file():
        raise HTTPException(404, "Không tìm thấy biểu đồ R.")
    return FileResponse(path)


@app.get("/api/runs")
def runs():
    return sorted(db.duplicate_candidates.distinct("run_id"), reverse=True)


@app.get("/api/pairs")
def queue(
    run_id: str = DEFAULT_RUN,
    algorithm: Literal["all", "high", "review_needed"] = "all",
    review: Literal["all", "pending", "merged", "kept_separate", "uncertain"] = "pending",
    company: str = "",
    cross: bool = False,
    user: dict = Depends(auth_service.require_roles("reviewer", "publisher", "admin")),
):
    filt = {"run_id": run_id, "candidate_source": {"$in": list(CANDIDATE_SOURCES)}}
    if algorithm != "all":
        filt["status"] = algorithm
    rows = list(db.duplicate_candidates.find(filt).sort([("jaccard", -1), ("_id", 1)]))
    ids = {r[k] for r in rows for k in ("id_low", "id_high")}
    jobs = {
        r["_id"]: r
        for r in db.jobs_raw.find(
            {"_id": {"$in": list(ids)}},
            {"company_name": 1, "job_industry": 1, "job_title": 1},
        )
    }
    decisions = {
        r["_id"]: r["status"]
        for r in db.review_decisions.find({"run_id": run_id}, {"status": 1})
    }
    results = []
    for row in rows:
        left, right = (jobs.get(row[k], {}) for k in ("id_low", "id_high"))
        is_cross = left.get("job_industry") != right.get("job_industry")
        status = decisions.get(row["_id"], "pending")
        name = left.get("company_name") or right.get("company_name") or ""
        if (
            (review != "all" and status != review)
            or (cross and not is_cross)
            or company.casefold() not in name.casefold()
        ):
            continue
        results.append(
            {
                "pair_id": row["_id"],
                "company": name,
                "jaccard": row["jaccard"],
                "algorithm": row["status"],
                "review": status,
                "cross": is_cross,
                "titles": [left.get("job_title"), right.get("job_title")],
            }
        )
    return results


@app.get("/api/pairs/{pair_id}")
def detail(pair_id: str, user: dict = Depends(auth_service.require_roles("reviewer", "publisher", "admin"))):
    row = candidate(pair_id)
    jobs = []
    for key in ("id_low", "id_high"):
        job_id = row[key]
        raw = db.jobs_raw.find_one({"_id": job_id}, browser_fields)
        clean = db.jobs_clean.find_one({"_id": job_id}, {"experience_norm": 1})
        if raw is None or clean is None:
            raise HTTPException(409, "Thiếu tin nguồn hoặc bản ghi chuẩn hóa.")
        jobs.append({**raw, "id": job_id, "unresolved": clean.get("experience_norm") == "unresolved"})
    flags = list(row.get("flags") or [])
    if jobs[0].get("job_industry") != jobs[1].get("job_industry"):
        flags.append("industry_diff")
    if any(not (j.get("requirements") or "").strip() for j in jobs):
        flags.append("requirements_missing")
    return {
        "pair_id": pair_id,
        "algorithm": row["status"],
        "jaccard": row["jaccard"],
        "jobs": jobs,
        "flags": flags,
        "conflicts": related_merges(row),
        "decision": db.review_decisions.find_one({"_id": pair_id}),
    }


@app.put("/api/pairs/{pair_id}/decision")
def decide(
    pair_id: str,
    decision: Decision,
    request: Request,
    user: dict = Depends(auth_service.require_roles("reviewer", "admin")),
):
    auth_service.require_write(request, user)
    if not decision.reason.strip():
        raise HTTPException(422, "Nhập lý do duyệt.")
    row = candidate(pair_id)
    ids = [row["id_low"], row["id_high"]]
    with write_lock:
        canonical, removed = None, None
        if decision.status == "merged":
            canonical = decision.canonical_id
            if canonical not in ids:
                raise HTTPException(422, "Chọn một tin trong cặp để giữ lại.")
            if related_merges(row):
                raise HTTPException(409, "Một tin trong cặp đã tham gia quyết định gộp khác.")
            if (
                db.jobs_clean.count_documents(
                    {"_id": {"$in": ids}, "$expr": {"$eq": ["$id", "$exact_canonical_id"]}}
                )
                != 2
            ):
                raise HTTPException(409, "Cần hai tin đại diện sau Exact Hash.")
            removed = next(i for i in ids if i != canonical)
        db.review_decisions.replace_one(
            {"_id": pair_id},
            {
                "_id": pair_id,
                "id_low": ids[0],
                "id_high": ids[1],
                "member_ids": ids,
                "run_id": row["run_id"],
                "status": decision.status,
                "canonical_id": canonical,
                "removed_id": removed,
                "reviewer": user["username"],
                "reason": decision.reason.strip(),
                "updated_at": datetime.now(timezone.utc),
            },
            upsert=True,
        )
    return detail(pair_id)


@app.get("/api/stats")
def statistics(user: dict = Depends(auth_service.require_roles("reviewer", "publisher", "admin"))):
    item = db.review_publication.find_one({"_id": "current"}, {"_id": 0})
    return item or {"version": None}


@app.post("/api/publish")
def publish(request: Request, user: dict = Depends(auth_service.require_roles("publisher", "admin"))):
    auth_service.require_write(request, user)
    with write_lock:
        removed = db.review_decisions.distinct("removed_id", {"status": "merged"})
        version = uuid4().hex
        dest = OUT / version
        dest.mkdir(parents=True)
        dimensions = ("company_key", "job_industry", "location_norm", "year")
        grouping = {k: {"$ifNull": [f"${k}", "(không rõ)"]} for k in dimensions}
        exact = {"$eq": ["$id", "$exact_canonical_id"]}
        cursor = db.jobs_clean.aggregate(
            [
                {
                    "$group": {
                        "_id": grouping,
                        "before_count": {"$sum": 1},
                        "exact_count": {"$sum": {"$cond": [exact, 1, 0]}},
                    }
                }
            ],
            allowDiskUse=True,
        )
        deductions = Counter(
            tuple((r.get(k) if r.get(k) is not None else "(không rõ)") for k in dimensions)
            for r in db.jobs_clean.find({"_id": {"$in": removed}}, dict.fromkeys(dimensions, 1))
        )
        totals = Counter()
        with (dest / "before_after.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([*dimensions, "before_count", "exact_count", "after_count"])
            for row in cursor:
                key = tuple(row["_id"][k] for k in dimensions)
                before, after_exact = row["before_count"], row["exact_count"]
                after = after_exact - deductions[key]
                writer.writerow([*key, before, after_exact, after])
                totals.update(before=before, exact=after_exact, after=after)
        try:
            subprocess.run(
                [
                    "Rscript",
                    "--vanilla",
                    str(ROOT / "src/r/04_demo_before_after.R"),
                    str(dest / "before_after.csv"),
                    str(dest / "demo_before_after.png"),
                    str(dest / "plot_data.csv"),
                ],
                check=True,
                timeout=90,
                capture_output=True,
                text=True,
            )
        except (subprocess.SubprocessError, OSError) as error:
            print(getattr(error, "stderr", None) or error, flush=True)
            raise HTTPException(500, "R không tạo được biểu đồ. Xem log dịch vụ web.") from error
        result = {
            "version": version,
            **totals,
            "merged": len(removed),
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
        db.review_publication.replace_one({"_id": "current"}, {"_id": "current", **result}, upsert=True)
        return result


@app.get("/api/exports/{version}/{filename}")
def export(
    version: str,
    filename: Literal["demo_before_after.png", "before_after.csv"],
    user: dict = Depends(auth_service.require_roles("reviewer", "publisher", "admin")),
):
    if not re.fullmatch("[0-9a-f]{32}", version) or not (OUT / version / filename).is_file():
        raise HTTPException(404, "Chưa có kết quả xuất bản.")
    return FileResponse(OUT / version / filename)
