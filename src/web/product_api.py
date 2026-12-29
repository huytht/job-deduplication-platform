"""Public job search and account routes for the Tinix product UI."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from src.web.search_index import SearchIndex
from src.web.unified_jobs import unified_jobs
from src.web.canonical_mapping import MAPPING_RUN, REPRESENTATIVES
from src.web.bm25 import scope_key, cursor_encode, cursor_decode
from src.web.industry_labels import aliases_for, grouped_industries
from src.web.demo_login import DEMO_ROLES, demo_available, demo_user
from src.web.demo_workspace import current, trusted_demo, WORKSPACE_COOKIE, LIFETIME
from pymongo.errors import DuplicateKeyError, PyMongoError

from src.web.auth import (
    COOKIE_NAME,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    ROLES,
    SESSION_SECONDS,
    AuthService,
    hash_password,
    normalize_username,
    session_token_hash,
    validate_password,
    verify_password,
)


SUMMARY_FIELDS = (
    "id",
    "job_title",
    "company_name",
    "year",
    "job_industry",
    "location",
    "experience_level",
    "salary",
)
SOURCE_FIELDS = (
    "id",
    "year",
    "job_title",
    "company_name",
    "location",
    "experience_level",
    "job_industry",
    "job_description",
    "requirements",
    "salary",
    "job_type",
    "education_level",
    "job_position",
    "benefits",
)
MAX_SAVED_JOBS = 500
USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}\Z")


def _body_object(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(400, "Dữ liệu yêu cầu không hợp lệ.")
    return payload


def _safe_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        instant = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return instant.isoformat()
    return str(value)


def _job_document(document: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    result = {field: _safe_value(document.get(field)) for field in fields}
    if result.get("id") is None and document.get("_id") is not None:
        result["id"] = _safe_value(document["_id"])
    return result


def _object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except Exception as error:
        raise HTTPException(404, "Không tìm thấy tài khoản.") from error


def _require_text(data: dict[str, Any], field: str, minimum: int, maximum: int) -> str:
    value = data.get(field)
    if not isinstance(value, str):
        raise HTTPException(422, "Dữ liệu yêu cầu không hợp lệ.")
    value = value.strip()
    if not minimum <= len(value) <= maximum:
        raise HTTPException(422, "Dữ liệu yêu cầu không hợp lệ.")
    return value


def _saved_job_items(db: Any, ids: list[int | str]) -> list[dict[str, Any]]:
    """Resolve owned saved references using public fields and current publication status."""
    historical_ids = [key for key in ids if isinstance(key, int)]
    published_ids = [key[len("published:"):] for key in ids
                     if isinstance(key, str) and key.startswith("published:")]
    raw_map = {
        row["_id"]: row
        for row in db.jobs_raw.find({"_id": {"$in": historical_ids}}, {field: 1 for field in SUMMARY_FIELDS})
    } if historical_ids else {}
    published_map = {
        row["_id"]: row
        for row in db.job_submissions.find(
            {"_id": {"$in": published_ids}, "status": "published"},
            {"content": 1, "published_at": 1},
        )
    } if published_ids else {}
    items = []
    for key in ids:
        published = isinstance(key, str) and key.startswith("published:")
        bare_id = key[len("published:"):] if published else key
        row = published_map.get(bare_id) if published else raw_map.get(key)
        item = {"id": bare_id, "job_id": key,
                "source": "published" if published else "historical", "available": row is not None}
        if row is not None:
            if published:
                item.update(_job_document({**row.get("content", {}), "id": bare_id}, SUMMARY_FIELDS))
                item["published_at"] = _safe_value(row.get("published_at"))
            else:
                item.update(_job_document(row, SUMMARY_FIELDS))
        items.append(item)
    return items


def create_product_router(db: Any, auth: AuthService, root: Path | None = None) -> APIRouter:
    router = APIRouter()
    project_root = root or Path(__file__).resolve().parents[2]
    filters_path = project_root / "outputs" / "product" / "job_filters.json"
    title_index = SearchIndex(project_root / "outputs" / "search_index")

    @router.get("/api/auth/me")
    async def auth_me(request: Request):
        user = await run_in_threadpool(auth.resolve_session, request)
        response = JSONResponse(
            {
                "user": auth.user_payload(user) if user else None,
                "csrf_token": user.get("_csrf_token") if user else None,
                "demo_workspace": current.get() is not None,
                "demo_roles": list(DEMO_ROLES) if demo_available(request) else [],
            }
        )
        if user is None and request.cookies.get(COOKIE_NAME):
            auth.clear_cookie(response, request)
        return response

    @router.post("/api/auth/login")
    async def login(request: Request):
        try:
            payload = _body_object(await request.json())
        except (ValueError, TypeError):
            payload = {}
        if "demo_role" in payload:
            limiter_key = "demo:" + (request.client.host if request.client else "unknown")
            retry_after = auth.login_limiter.retry_after(limiter_key)
            if retry_after:
                raise HTTPException(429, "Thử lại sau ít phút.", headers={"Retry-After": str(retry_after)})
            try:
                slot = None
                if trusted_demo(request):
                    auth.require_same_origin(request)
                    if not isinstance(payload["demo_role"], str) or payload["demo_role"] not in DEMO_ROLES:
                        raise HTTPException(422, "Vai trò không hợp lệ.")
                    if await run_in_threadpool(auth.resolve_session, request):
                        raise HTTPException(409, "Vui lòng đăng xuất trước khi đổi vai trò.")
                    slot = await db.acquire(request.cookies.get(WORKSPACE_COOKIE), create=True)
                    current.set(slot)
                user = await run_in_threadpool(demo_user, db, auth, request, payload["demo_role"])
            except HTTPException:
                auth.login_limiter.record_failure(limiter_key)
                raise
            previous = request.cookies.get(COOKIE_NAME)
            if previous:
                await run_in_threadpool(db.app_sessions.delete_one, {"_id": session_token_hash(previous)})
            token, csrf_token = await run_in_threadpool(auth.create_session, user["_id"], bool(slot))
            auth.login_limiter.clear(limiter_key)
            response = JSONResponse({"user": auth.user_payload(user), "csrf_token": csrf_token})
            auth._cookie(response, request, token)
            if slot:
                response.set_cookie(WORKSPACE_COOKIE, slot.key, max_age=LIFETIME,
                                    httponly=True, secure=True, samesite="lax", path="/")
            return response
        username_raw = payload.get("username")
        password = payload.get("password")
        username = normalize_username(username_raw) if isinstance(username_raw, str) else ""
        limiter_key = username or "<empty>"
        if request.headers.get("origin"):
            auth.require_same_origin(request)
        if not isinstance(password, str) or not 1 <= len(password) <= PASSWORD_MAX_LENGTH or not USERNAME_RE.fullmatch(username):
            auth.login_limiter.record_failure(limiter_key)
            raise HTTPException(401, "Tên đăng nhập hoặc mật khẩu không đúng.")
        retry_after = auth.login_limiter.retry_after(limiter_key)
        if retry_after:
            raise HTTPException(429, "Thử đăng nhập lại sau ít phút.", headers={"Retry-After": str(retry_after)})
        user = await run_in_threadpool(auth.verify_login, username, password)
        if user is None:
            auth.login_limiter.record_failure(limiter_key)
            raise HTTPException(401, "Tên đăng nhập hoặc mật khẩu không đúng.")
        auth.login_limiter.clear(limiter_key)
        token, csrf_token = await run_in_threadpool(auth.create_session, user["_id"])
        response = JSONResponse({"user": auth.user_payload(user), "csrf_token": csrf_token})
        auth._cookie(response, request, token)
        return response

    @router.post("/api/auth/logout")
    async def logout(request: Request, user: dict[str, Any] = Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        await run_in_threadpool(db.app_sessions.delete_one, {"_id": user["_session_id"]})
        response = JSONResponse({"ok": True})
        auth.clear_cookie(response, request)
        return response

    @router.post("/api/auth/password")
    async def change_password(request: Request, user: dict[str, Any] = Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        try:
            payload = _body_object(await request.json())
        except (ValueError, TypeError):
            raise HTTPException(422, "Dữ liệu yêu cầu không hợp lệ.")
        current_password = payload.get("current_password")
        new_password = payload.get("new_password")
        if not isinstance(current_password, str) or not isinstance(new_password, str) or not validate_password(new_password):
            raise HTTPException(422, f"Mật khẩu mới cần từ {PASSWORD_MIN_LENGTH} đến {PASSWORD_MAX_LENGTH} ký tự.")
        if not await run_in_threadpool(verify_password, current_password, user.get("password_hash")):
            raise HTTPException(400, "Mật khẩu hiện tại không chính xác.")
        now = datetime.now(timezone.utc)
        new_hash = await run_in_threadpool(hash_password, new_password)

        def update_password():
            changed = db.app_users.update_one(
                {"_id": user["_id"], "password_hash": user.get("password_hash")},
                {"$set": {"password_hash": new_hash, "password_changed_at": now, "updated_at": now}},
            )
            if not getattr(changed, "matched_count", 0):
                return False
            db.app_sessions.delete_many({"user_id": user["_id"], "_id": {"$ne": user["_session_id"]}})
            return True

        if not await run_in_threadpool(update_password):
            raise HTTPException(409, "Tài khoản vừa được cập nhật. Tải lại rồi thử lại.")
        return {"ok": True}

    @router.get("/api/jobs")
    def list_jobs(
        q: str = Query(default="", max_length=80),
        company: str = Query(default="", max_length=80),
        location: str = Query(default="", max_length=80),
        industry: str = Query(default="", max_length=160),
        year: int | None = Query(default=None, ge=1900, le=2100),
        after: str | None = Query(default=None, max_length=240),
        limit: int = Query(default=20, ge=1, le=50),
        peek_pages: int = Query(default=0, ge=0, le=5),
        salary_band: str = Query(default="", pattern="^(|lt10|10_20|20_30|gte30|negotiable|unknown)$"),
        experience_band: str = Query(default="", pattern="^(|no_experience|lt1|1_3|3_5|gte5|unknown)$"),
        education: str = Query(default="", max_length=160),
        search_mode: str = Query(default="contains", pattern="^(contains|title_terms|bm25)$"),
        representative_only: bool = Query(default=False),
        source: str = Query(default="historical", pattern="^(all|published|historical)$"),
        mapping_run_id: str = Query(default=MAPPING_RUN, max_length=80),
    ):
        filters = dict(q=q, company=company, location=location, industry=industry, year=year,
                       salary_band=salary_band, experience_band=experience_band, education=education,
                       search_mode=search_mode, representative_only=representative_only,
                       mapping_run_id=mapping_run_id)
        if source == "historical":
            return historical_jobs(**filters, after=after, limit=limit, peek_pages=peek_pages)
        if mapping_run_id != MAPPING_RUN:
            raise HTTPException(422, "Phiên ánh xạ đã thay đổi. Tìm lại từ trang đầu.")
        if source == "all" and representative_only and not title_index.mapping.manifest():
            raise HTTPException(503, "Bộ lọc tin đại diện chưa sẵn sàng.")
        return unified_jobs(db, title_index, historical_jobs, source=source, filters=filters,
                            after=after, limit=limit, peek_pages=peek_pages)

    def historical_jobs(*, q, company, location, industry, year, after, limit, peek_pages,
                        salary_band, experience_band, education, search_mode,
                        representative_only, mapping_run_id, _with_cursors=False):
        if mapping_run_id != MAPPING_RUN:
            raise HTTPException(422,"Phiên ánh xạ đã thay đổi. Tìm lại từ trang đầu.")
        if representative_only and not title_index.mapping.manifest():
            raise HTTPException(503,"Bộ lọc tin đại diện chưa sẵn sàng.")
        manifest = title_index.manifest()
        page_scope = scope_key(manifest or {"run_id":"mongo-historical"},q,company,location,industry,year,salary_band,experience_band,education,representative_only,mapping_run_id)+":"+search_mode+":"+q.strip().casefold()
        import hashlib
        page_scope=hashlib.sha256(page_scope.encode()).hexdigest()[:24]
        def page_cursor(job_id): return cursor_encode(page_scope,0,int(job_id))
        page_after=0
        if after is not None and (search_mode != "bm25" or not q.strip()):
            try: _,page_after=cursor_decode(after,page_scope)
            except ValueError as error: raise HTTPException(400,str(error)) from error
        effective_peek = min(peek_pages, 4 if limit <= 20 else 3)
        fetch_window = limit * (1 + effective_peek) + 1
        query: dict[str, Any] = {}
        advanced=dict(salary_band=salary_band,experience_band=experience_band,education=education)
        # A structured-only request has no Mongo text/regex semantics. Resolve
        # it on the immutable index and retain the original contains page shape.
        structured = (
            search_mode == "contains" and manifest is not None
            and not (q.strip() or company.strip() or location.strip())
            and (any(advanced.values()) or representative_only)
        )
        if search_mode == "contains" and not structured:
            if any(advanced.values()):
                try:query.update(title_index.job_filters.mongo_predicates(**advanced))
                except ValueError as error:raise HTTPException(422,str(error)) from error
                except (OSError,sqlite3.Error):raise HTTPException(503,"Bộ lọc lương, kinh nghiệm và học vấn chưa sẵn sàng.")
            if q.strip():
                escaped = re.escape(q.strip())
                query["$or"] = [
                    {"job_title": {"$regex": escaped, "$options": "i"}},
                    {"company_name": {"$regex": escaped, "$options": "i"}},
                    {"job_description": {"$regex": escaped, "$options": "i"}},
                ]
            if company.strip():
                query["company_name"] = {"$regex": re.escape(company.strip()), "$options": "i"}
            if location.strip():
                query["location"] = {"$regex": re.escape(location.strip()), "$options": "i"}
            if industry.strip():
                try:
                    variants = title_index.industry_aliases(industry)
                except (OSError, sqlite3.Error):
                    try:
                        variants = aliases_for(industry, db.jobs_raw.distinct("job_industry", maxTimeMS=1000))
                    except PyMongoError as error:
                        raise HTTPException(503, "Bộ lọc ngành nghề hiện chưa tải được.") from error
                query["job_industry"] = {"$in": variants}
            if year is not None:
                query["year"] = year
            if after is not None:
                query["_id"] = {"$gt": page_after}
        index_meta = None
        ranked_rows = None
        rank_scope = None
        all_ids = None
        ids: list[int] = []
        if search_mode == "bm25" and q.strip():
            try:
                ranked_rows, index_meta, rank_scope = title_index.ranked(
                    q=q, company=company, location=location, industry=industry, year=year, after=after, limit=fetch_window, representative_only=representative_only, **advanced
                )
                page_ranked = ranked_rows[:limit]
                ids = [r["id"] for r in page_ranked]
                query = {"_id": {"$in": ids}}
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            except (OSError, sqlite3.Error):
                raise HTTPException(503, "Xếp hạng tìm kiếm đang bận. Chọn tìm đủ từ hoặc thử lại sau.")
        elif structured or search_mode in ("title_terms", "bm25"):
            try:
                matches, index_meta = title_index.search(
                    q="" if structured else q, company="" if structured else company,
                    location="" if structured else location, industry=industry.strip() if structured else industry,
                    year=year, after=page_after, limit=limit + 1 if structured else fetch_window,
                    representative_only=representative_only, **advanced
                )
                if structured:
                    ids = matches
                else:
                    all_ids = matches
                    ids = matches[:limit]
                query = {"_id": {"$in": ids}}
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            except (OSError, sqlite3.Error):
                raise HTTPException(503, "Chỉ mục tìm kiếm đang được cập nhật. Chọn tìm trong nội dung hoặc thử lại sau.")
        if index_meta is not None and not ids:
            rows = []
        else:
            try:
                if representative_only and index_meta is None:
                    # Stream matching source rows in bounded batches; join the pinned
                    # membership snapshot BEFORE taking a page. Never filter a page
                    # already truncated to limit or construct a 478k-element $in list.
                    from itertools import islice
                    cursor=db.jobs_raw.find(query,{field:1 for field in SUMMARY_FIELDS}).sort([("_id",1)]).batch_size(128).max_time_ms(5000)
                    rows=[]
                    try:
                        while len(rows)<limit+1:
                            batch=list(islice(cursor,128))
                            if not batch:break
                            flags=title_index.mapping.flags([int(row["id"]) for row in batch])
                            if len(flags)!=len(batch):raise HTTPException(503,"Ánh xạ và dữ liệu nguồn chưa đồng bộ.")
                            rows.extend(row for row in batch if flags[int(row["id"])][1])
                        rows=rows[:limit+1]
                    finally:cursor.close()
                else:
                    cursor = db.jobs_raw.find(query, {field: 1 for field in SUMMARY_FIELDS})
                    rows = list(cursor.sort([("_id", 1)]).limit(limit + 1).max_time_ms(1500))
            except PyMongoError as error:
                raise HTTPException(503, "Tìm kiếm đang bận. Thử lại sau.") from error
        if index_meta is not None and len(rows) != len(ids):
            raise HTTPException(503, "Chỉ mục và nguồn dữ liệu chưa đồng bộ. Cần cập nhật chỉ mục.")

        page_cursors: list[str] = []
        has_more_after_peek = False
        window_count: int | None = None
        if ranked_rows is not None:
            page_ranked = ranked_rows[:limit]
            by_id = {int(row["_id"]): row for row in rows}
            ordered = [{**by_id[r["id"]], "bm25_score": r["score"]} for r in page_ranked]
            items = [_job_document(row, SUMMARY_FIELDS) for row in ordered]
            for item, r in zip(items, page_ranked):
                item["bm25_score"] = r["score"]
            has_more = len(ranked_rows) > limit
            next_cursor = (
                cursor_encode(rank_scope, ranked_rows[limit - 1]["score"], ranked_rows[limit - 1]["id"])
                if has_more and items
                else None
            )
            if peek_pages > 0:
                page_cursors = [
                    cursor_encode(rank_scope, ranked_rows[step * limit - 1]["score"], ranked_rows[step * limit - 1]["id"])
                    for step in range(1, effective_peek + 1)
                    if len(ranked_rows) > step * limit
                ]
                has_more_after_peek = len(ranked_rows) > limit * (1 + effective_peek)
                window_count = min(len(ranked_rows), limit * (1 + effective_peek))
        elif all_ids is not None:
            items = [_job_document(row, SUMMARY_FIELDS) for row in rows[:limit]]
            has_more = len(all_ids) > limit
            next_cursor = page_cursor(items[-1]["id"]) if has_more and items else None
            if peek_pages > 0:
                page_cursors = [
                    page_cursor(all_ids[step * limit - 1])
                    for step in range(1, effective_peek + 1)
                    if len(all_ids) > step * limit
                ]
                has_more_after_peek = len(all_ids) > limit * (1 + effective_peek)
                window_count = min(len(all_ids), limit * (1 + effective_peek))
        else:
            has_more = len(rows) > limit
            items = [_job_document(row, SUMMARY_FIELDS) for row in rows[:limit]]
            next_cursor = page_cursor(items[-1]["id"]) if has_more and items else None
            if peek_pages > 0:
                page_cursors = [next_cursor] if next_cursor else []
                has_more_after_peek = bool(next_cursor)
                window_count = None if has_more else len(items)

        if title_index.mapping.manifest():
            try:
                flags=title_index.mapping.flags([item["id"] for item in items])
                for item in items:
                    if item["id"] in flags:item["is_auto_canonical"]=flags[item["id"]][1]
            except (OSError,sqlite3.Error):
                if representative_only:raise HTTPException(503,"Phiên ánh xạ chưa sẵn sàng.")
        payload: dict[str, Any] = {
            "mapping_run_id":MAPPING_RUN,
            "representative_only":representative_only,
            "representative_filter_semantics":"before_pagination; BM25 statistics use all 606878 historical documents",
            "items": items,
            "next_cursor": next_cursor,
            "search_semantics": search_mode,
            "index_run": index_meta["run_id"] if index_meta and not structured else None,
        }
        if peek_pages > 0:
            payload["page_cursors"] = page_cursors
            payload["has_more_after_peek"] = has_more_after_peek
            payload["window_count"] = window_count
        for item in items:
            item["source"] = "historical"
        if _with_cursors:
            payload["_item_cursors"] = [
                cursor_encode(rank_scope, row["score"], row["id"])
                for row in page_ranked
            ] if ranked_rows is not None else [page_cursor(item["id"]) for item in items]
        return payload

    @router.get("/api/search-index")
    def index_status():
        meta=title_index.manifest()
        return {"mapping_run_id":MAPPING_RUN,"representative_filter_available":bool(title_index.mapping.manifest()),"representative_count":REPRESENTATIVES,"bm25_corpus_scope":"historical_global_606878","available":bool(meta), "bm25_available":bool(meta and meta.get("schema_version")==2), **({k:meta[k] for k in ('run_id','rows','postings','distinct_terms','created_at','coverage')} if meta else {})}

    def index_filter_data(allowed=None):
        try:
            counts=title_index.industry_counts()
            _,counts=grouped_industries(allowed if allowed is not None else counts, counts)
            return {"title_index_available":True,"bm25_available":bool((title_index.manifest() or {}).get("schema_version")==2),"industry_counts":counts,"facet_scope":"historical_global","locations":title_index.location_suggestions(),"location_scope":"observed_historical_province_labels"}
        except (OSError,sqlite3.Error):
            return {"title_index_available":False,"industry_counts":{},"locations":[]}

    def load_job_filters():
        if filters_path.is_file():
            try:
                payload = json.loads(filters_path.read_text(encoding="utf-8"))
                industries = payload.get("industries")
                years = payload.get("years")
                if isinstance(industries, list) and isinstance(years, list):
                    index_data = index_filter_data(industries)
                    return {
                        **index_data,
                        **title_index.job_filters.options(),
                        "industries": sorted(index_data["industry_counts"]) if index_data.get("title_index_available") else grouped_industries(industries)[0],
                        "years": sorted({int(value) for value in years if isinstance(value, int) and not isinstance(value, bool)}),
                    }
            except (OSError, ValueError, TypeError):
                pass
        try:
            industries = db.jobs_raw.distinct("job_industry", maxTimeMS=1000)
            years = db.jobs_raw.distinct("year", maxTimeMS=1000)
        except PyMongoError as error:
            raise HTTPException(503, "Bộ lọc hiện chưa tải được.") from error
        index_data = index_filter_data(industries)
        return {
            **index_data,
            **title_index.job_filters.options(),
            "industries": sorted(index_data["industry_counts"]) if index_data.get("title_index_available") else grouped_industries(industries)[0],
            "years": sorted({int(value) for value in years if isinstance(value, (int, float)) and not isinstance(value, bool)}),
        }

    # Only the public, data-derived options are shared. Serialize the first
    # load to avoid re-parsing every historical location on simultaneous opens.
    filter_lock = Lock()
    cached_options = None
    cached_version = None

    def filter_version():
        try:
            meta = title_index.manifest()
            if not meta:
                return None
            index = title_index.root / "runs" / meta["run_id"]
            filters = title_index.job_filters.snapshot()
            files = (filters_path, title_index.root / "current.json",
                     title_index.job_filters.root / "current.json",
                     index / "manifest.json", index / "search.sqlite3",
                     filters / "manifest.json", filters / "filters.sqlite3")
            return tuple((st.st_ino, st.st_mtime_ns, st.st_size)
                         for st in (path.stat() for path in files))
        except OSError:
            return None

    def historical_filter_options():
        nonlocal cached_version, cached_options
        version = filter_version()
        if version is None:
            return load_job_filters()
        with filter_lock:
            if version == cached_version:
                return cached_options
            options = load_job_filters()
            if (options["title_index_available"]
                    and options["advanced_filters_available"] and filter_version() == version):
                cached_version, cached_options = version, options
            return options

    @router.get("/api/jobs-filters")
    def job_filters(source: Literal["historical", "all", "published"] = "historical"):
        if source == "historical":
            return historical_filter_options()
        # Never mix publication-dependent counts into the historical snapshot cache.
        from src.web.feed_filters import feed_filter_options
        historical = historical_filter_options() if source == "all" else None
        return feed_filter_options(db.job_submissions, historical)

    @router.get("/api/jobs/{job_id}")
    def job_detail(job_id: int):
        try:
            raw = db.jobs_raw.find_one({"_id": job_id}, {field: 1 for field in SOURCE_FIELDS})
        except PyMongoError as error:
            raise HTTPException(503, "Chi tiết tin hiện chưa tải được.") from error
        if raw is None:
            raise HTTPException(404, "Không tìm thấy tin tuyển dụng.")
        clean = db.jobs_clean.find_one({"_id": job_id}, {"exact_canonical_id": 1}) or {}
        try:
            stored_clusters = list(
                db.auto_clusters.find(
                    {"$or": [{"canonical_id": job_id}, {"member_ids": job_id}]},
                    {"canonical_id": 1, "cluster_size": 1},
                )
                .sort([("cluster_size", -1), ("_id", 1)])
                .limit(10)
                .max_time_ms(500)
            )
        except PyMongoError as error:
            raise HTTPException(503, "Thông tin cụm hiện chưa tải được.") from error
        clusters = [
            {
                "cluster_id": str(row.get("_id", "")),
                "canonical_id": int(row["canonical_id"]) if row.get("canonical_id") is not None else None,
                "cluster_size": int(row.get("cluster_size", 0)),
            }
            for row in stored_clusters
        ]
        return {
            "job": _job_document(raw, SOURCE_FIELDS),
            "exact_canonical_id": clean.get("exact_canonical_id"),
            "clusters": clusters,
            "cluster_lookup_scope": "published_subset",
        }

    def saved_job_key(value: str) -> int | str:
        if value.startswith("published:"):
            if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value[len("published:"):]):
                return value
        elif re.fullmatch(r"[+-]?[0-9]+", value) and len(value) <= 20:
            numeric = int(value)
            if -(2**63) <= numeric < 2**63:
                return numeric
        raise HTTPException(422, "Mã tin tuyển dụng không hợp lệ.")

    @router.get("/api/saved-jobs")
    def saved_jobs(user: dict[str, Any] = Depends(auth.require_authenticated)):
        try:
            saved = list(
                db.app_saved_jobs.find({"user_id": user["_id"]}, {"job_id": 1, "saved_at": 1})
                .sort([("saved_at", -1), ("job_id", -1)])
                .max_time_ms(1000)
            )
            total = db.app_saved_jobs.count_documents({"user_id": user["_id"]}, maxTimeMS=1000)
            ids = [row["job_id"] for row in saved]
            items = _saved_job_items(db, ids)
        except PyMongoError as error:
            raise HTTPException(503, "Danh sách tin đã lưu hiện chưa tải được.") from error
        return {"items": items, "total": total}

    @router.put("/api/saved-jobs/{job_id}")
    def save_job(job_id: str, request: Request, user: dict[str, Any] = Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        job_id = saved_job_key(job_id)
        if isinstance(job_id, str):
            exists = db.job_submissions.find_one(
                {"_id": job_id[len("published:"):], "status": "published"}, {"_id": 1})
        else:
            exists = db.jobs_raw.find_one({"_id": job_id}, {"_id": 1})
        if exists is None:
            raise HTTPException(404, "Không tìm thấy tin tuyển dụng.")
        selector = {"user_id": user["_id"], "job_id": job_id}
        with auth.saved_jobs_lock:
            if db.app_saved_jobs.find_one(selector, {"_id": 1}) is None:
                count = db.app_saved_jobs.count_documents({"user_id": user["_id"]})
                if count >= MAX_SAVED_JOBS:
                    raise HTTPException(409, f"Bạn đã lưu tối đa {MAX_SAVED_JOBS} tin.")
            try:
                db.app_saved_jobs.update_one(
                    selector,
                    {"$setOnInsert": {"saved_at": datetime.now(timezone.utc)}},
                    upsert=True,
                )
            except DuplicateKeyError:
                # A concurrent request may have inserted the same user/job pair.
                if db.app_saved_jobs.find_one(selector, {"_id": 1}) is None:
                    raise
        return {"saved": True}

    @router.delete("/api/saved-jobs/{job_id}")
    def unsave_job(job_id: str, request: Request, user: dict[str, Any] = Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        job_id = saved_job_key(job_id)
        db.app_saved_jobs.delete_one({"user_id": user["_id"], "job_id": job_id})
        return {"saved": False}

    @router.get("/api/admin/users")
    def admin_users(user: dict[str, Any] = Depends(auth.require_roles("admin"))):
        try:
            users = list(
                db.app_users.find({}, {"username": 1, "display_name": 1, "role": 1, "active": 1})
                .sort([("username", 1)])
                .max_time_ms(500)
            )
        except PyMongoError as error:
            raise HTTPException(503, "Danh sách tài khoản hiện chưa tải được.") from error
        return {
            "items": [
                {
                    "id": str(row["_id"]),
                    "username": row.get("username", ""),
                    "display_name": row.get("display_name", ""),
                    "role": row.get("role", "viewer"),
                    "active": bool(row.get("active", False)),
                }
                for row in users
            ]
        }

    @router.post("/api/admin/users")
    async def create_user(request: Request, actor: dict[str, Any] = Depends(auth.require_roles("admin"))):
        auth.require_write(request, actor)
        try:
            payload = _body_object(await request.json())
        except (ValueError, TypeError):
            raise HTTPException(422, "Dữ liệu yêu cầu không hợp lệ.")
        username = normalize_username(_require_text(payload, "username", 3, 64))
        display_name = _require_text(payload, "display_name", 1, 100)
        role = payload.get("role")
        password = payload.get("password")
        if not USERNAME_RE.fullmatch(username) or role not in ROLES or not validate_password(password):
            raise HTTPException(422, "Tên đăng nhập, vai trò hoặc mật khẩu không hợp lệ.")
        now = datetime.now(timezone.utc)
        password_hash = await run_in_threadpool(hash_password, password)
        document = {
            "username": username,
            "display_name": display_name,
            "role": role,
            "active": True,
            "password_hash": password_hash,
            "created_at": now,
            "updated_at": now,
            "password_changed_at": now,
        }
        try:
            inserted = await run_in_threadpool(db.app_users.insert_one, document)
        except DuplicateKeyError as error:
            raise HTTPException(409, "Tên đăng nhập đã được sử dụng.") from error
        created = {**document, "_id": inserted.inserted_id}
        return {"user": auth.user_payload(created)}

    @router.patch("/api/admin/users/{user_id}")
    async def update_user(user_id: str, request: Request, actor: dict[str, Any] = Depends(auth.require_roles("admin"))):
        auth.require_write(request, actor)
        try:
            payload = _body_object(await request.json())
        except (ValueError, TypeError):
            raise HTTPException(422, "Dữ liệu yêu cầu không hợp lệ.")
        changes: dict[str, Any] = {}
        if "active" in payload:
            if type(payload["active"]) is not bool:
                raise HTTPException(422, "Trạng thái tài khoản không hợp lệ.")
            changes["active"] = payload["active"]
        if "role" in payload:
            if payload["role"] not in ROLES:
                raise HTTPException(422, "Vai trò không hợp lệ.")
            changes["role"] = payload["role"]
        if not changes:
            raise HTTPException(422, "Chưa có thay đổi tài khoản.")
        target_id = _object_id(user_id)
        def perform_update():
            with auth.admin_lock:
                current = db.app_users.find_one({"_id": target_id})
                if current is None:
                    raise HTTPException(404, "Không tìm thấy tài khoản.")
                next_active = changes.get("active", bool(current.get("active", False)))
                next_role = changes.get("role", current.get("role"))
                is_active_admin = bool(current.get("active")) and current.get("role") == "admin"
                remains_active_admin = bool(next_active) and next_role == "admin"
                if is_active_admin and not remains_active_admin:
                    active_admins = db.app_users.count_documents({"role": "admin", "active": True})
                    if active_admins <= 1:
                        raise HTTPException(409, "Không thể vô hiệu hóa hoặc hạ quyền quản trị viên cuối cùng.")
                changes["updated_at"] = datetime.now(timezone.utc)
                db.app_users.update_one({"_id": target_id}, {"$set": changes})
                return db.app_users.find_one({"_id": target_id})

        updated = await run_in_threadpool(perform_update)
        return {
            "user": {
                "id": str(updated["_id"]),
                "username": updated.get("username", ""),
                "display_name": updated.get("display_name", ""),
                "role": updated.get("role", "viewer"),
                "active": bool(updated.get("active", False)),
            }
        }

    return router
