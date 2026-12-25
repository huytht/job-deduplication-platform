"""Read-only public historical insights & private personal overview endpoints."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from threading import Lock
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from src.web.auth import AuthService
from src.web.job_filter_fields import PARSER_POLICY_VERSION
from src.web.product_api import SUMMARY_FIELDS, _job_document

INSIGHTS_VERSION = 1
EXPECTED_ROWS = 606878
IN_PROGRESS_STATUSES = ("submitted", "under_review", "approved")
RUN_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")


def _utc_iso(value: Any) -> str:
    if isinstance(value, datetime):
        dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return dt.isoformat()
    return str(value or "")


def _sort_key_dt(value: Any) -> float:
    if isinstance(value, datetime):
        dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return dt.timestamp()
    if isinstance(value, str) and value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return 0.0
    return 0.0


def _latest_reason(timeline: Any, actions: tuple[str, ...]) -> str:
    if not isinstance(timeline, list):
        return ""
    for event in reversed(timeline):
        if isinstance(event, dict) and event.get("action") in actions and event.get("reason"):
            return str(event["reason"])
    return ""


class UserInsightsStore:
    def __init__(self, project_root: Path):
        self.project_root = Path(project_root)
        self.insights_root = self.project_root / "outputs" / "user_insights"
        self.search_root = self.project_root / "outputs" / "search_index"
        self.filter_root = self.project_root / "outputs" / "product_job_filters"
        self._lock = Lock()
        self._cached_key: tuple[str, str, str] | None = None
        self._cached_data: dict[str, Any] | None = None

    def _read_run_id(self, root: Path, label: str) -> str:
        try:
            run_id = json.loads((root / "current.json").read_text(encoding="utf-8"))["run_id"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise FileNotFoundError(f"{label} pointer unavailable") from error
        if not isinstance(run_id, str) or not RUN_ID_RE.fullmatch(run_id):
            raise FileNotFoundError(f"{label} pointer invalid")
        return run_id

    def load(self) -> tuple[dict[str, Any], str]:
        insights_run = self._read_run_id(self.insights_root, "user_insights")
        index_run = self._read_run_id(self.search_root, "search_index")
        filter_run = self._read_run_id(self.filter_root, "product_job_filters")
        cache_key = (insights_run, index_run, filter_run)

        with self._lock:
            if self._cached_key == cache_key and self._cached_data is not None:
                return self._cached_data, insights_run

        snapshot_dir = self.insights_root / "runs" / insights_run
        try:
            manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
            if manifest.get("version") != INSIGHTS_VERSION:
                raise ValueError("Unsupported insights version")
            if manifest.get("parser_policy_version") != PARSER_POLICY_VERSION:
                raise ValueError("Parser policy mismatch")
            if manifest.get("index_run") != index_run or manifest.get("filter_run") != filter_run:
                raise ValueError("Insights snapshot is stale")
            if manifest.get("rows") != EXPECTED_ROWS:
                raise ValueError("Incomplete insights snapshot")
            payload = json.loads((snapshot_dir / "insights.json").read_text(encoding="utf-8"))
            if payload.get("index_run") != index_run or payload.get("filter_run") != filter_run:
                raise ValueError("Insights payload incompatible with active sidecars")
            if "scopes" not in payload or "all" not in payload["scopes"] or "year_series" not in payload:
                raise ValueError("Insights payload missing required sections")
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise FileNotFoundError("User insights snapshot unavailable") from error

        with self._lock:
            self._cached_key = cache_key
            self._cached_data = payload
        return payload, insights_run


def create_user_insights_router(db: Any, auth: AuthService, root: Path | None = None) -> APIRouter:
    router = APIRouter()
    project_root = root or Path(__file__).resolve().parents[2]
    store = UserInsightsStore(project_root)

    @router.get("/api/jobs-insights")
    def jobs_insights(year: int | None = Query(default=None, ge=1900, le=2100)):
        try:
            payload, insights_run = store.load()
        except FileNotFoundError as error:
            raise HTTPException(503, "Dữ liệu thống kê khám phá chưa sẵn sàng. Vui lòng thử lại sau.") from error

        available_years = [int(y) for y in payload.get("available_years", [])]
        if year is not None and year not in available_years:
            raise HTTPException(422, "Năm được chọn không có trong phạm vi dữ liệu lịch sử.")

        scope_key = "all" if year is None else str(year)
        scope_data = payload["scopes"].get(scope_key)
        if not scope_data:
            raise HTTPException(503, "Dữ liệu thống kê cho năm đã chọn chưa sẵn sàng.")

        return {
            "scope": {
                "source": "historical_tinix",
                "label": "Kho tin tham khảo 2022–2026",
                "selected_year": year,
                "available_years": available_years,
                "index_run": payload.get("index_run"),
                "filter_run": payload.get("filter_run"),
                "parser_policy_version": payload.get("parser_policy_version"),
                "insights_run": insights_run,
                "created_at": payload.get("created_at"),
            },
            "totals": scope_data["totals"],
            "industry": scope_data["industry"],
            "year": payload["year_series"],
            "salary": scope_data["salary"],
            "experience": scope_data["experience"],
            "education": scope_data["education"],
        }

    @router.get("/api/me/overview")
    def my_overview(user: dict[str, Any] = Depends(auth.require_authenticated)):
        try:
            submissions = list(
                db.job_submissions.find(
                    {"owner_id": user["_id"]},
                    {
                        "_id": 1,
                        "status": 1,
                        "version": 1,
                        "content.job_title": 1,
                        "content.company_name": 1,
                        "updated_at": 1,
                        "timeline": 1,
                    },
                ).max_time_ms(1500)
            )
            saved_rows = list(
                db.app_saved_jobs.find({"user_id": user["_id"]}, {"job_id": 1, "saved_at": 1})
                .sort([("saved_at", -1), ("job_id", -1)])
                .max_time_ms(1000)
            )
            saved_total = int(db.app_saved_jobs.count_documents({"user_id": user["_id"]}, maxTimeMS=1000))
            recent_saved_rows = saved_rows[:6]
            recent_ids = [r["job_id"] for r in recent_saved_rows]
            raw_map = (
                {
                    row["_id"]: row
                    for row in db.jobs_raw.find({"_id": {"$in": recent_ids}}, {f: 1 for f in SUMMARY_FIELDS})
                }
                if recent_ids
                else {}
            )
        except PyMongoError as error:
            raise HTTPException(503, "Chưa tải được tổng quan cá nhân. Vui lòng thử lại sau.") from error

        by_status_counter: Counter[str] = Counter()
        action_candidates: list[dict[str, Any]] = []
        activity_events: list[dict[str, Any]] = []

        for row in submissions:
            status = str(row.get("status") or "draft")
            by_status_counter[status] += 1
            content = row.get("content") if isinstance(row.get("content"), dict) else {}
            job_title = str(content.get("job_title") or "Bản nháp chưa có tiêu đề")
            company_name = str(content.get("company_name") or "")
            timeline = row.get("timeline") if isinstance(row.get("timeline"), list) else []
            updated_at = row.get("updated_at")

            if status in ("needs_changes", "draft"):
                action_candidates.append(
                    {
                        "_sort_pri": 0 if status == "needs_changes" else 1,
                        "_sort_ts": _sort_key_dt(updated_at),
                        "id": str(row["_id"]),
                        "job_title": job_title,
                        "company_name": company_name,
                        "status": status,
                        "version": int(row.get("version") or 1),
                        "updated_at": _utc_iso(updated_at),
                        "reason": _latest_reason(timeline, ("request_changes",)) if status == "needs_changes" else "",
                    }
                )

            for ev in timeline:
                if not isinstance(ev, dict):
                    continue
                activity_events.append(
                    {
                        "_sort_ts": _sort_key_dt(ev.get("at")),
                        "submission_id": str(row["_id"]),
                        "job_title": job_title,
                        "status": status,
                        "action": str(ev.get("action") or ""),
                        "actor": str(ev.get("actor") or ""),
                        "at": _utc_iso(ev.get("at")),
                        "reason": str(ev.get("reason") or ""),
                    }
                )

        action_candidates.sort(key=lambda item: (item["_sort_pri"], -item["_sort_ts"], item["id"]))
        action_items = [
            {k: v for k, v in item.items() if not k.startswith("_sort_")}
            for item in action_candidates[:8]
        ]

        activity_events.sort(key=lambda item: (-item["_sort_ts"], item["submission_id"]))
        recent_activity = [
            {k: v for k, v in ev.items() if not k.startswith("_sort_")}
            for ev in activity_events[:12]
        ]

        recent_saved = []
        for srow in recent_saved_rows:
            raw = raw_map.get(srow["job_id"])
            if not raw:
                continue
            item = _job_document(raw, SUMMARY_FIELDS)
            item["saved_at"] = _utc_iso(srow.get("saved_at"))
            recent_saved.append(item)

        by_status = dict(by_status_counter)
        submissions_total = len(submissions)
        draft_count = int(by_status.get("draft", 0))
        needs_changes_count = int(by_status.get("needs_changes", 0))
        in_progress_count = sum(int(by_status.get(s, 0)) for s in IN_PROGRESS_STATUSES)
        published_count = int(by_status.get("published", 0))

        payload = {
            "scope": "own",
            "counts_are": "current_state",
            "activity_scope": "all_own_submissions",
            "kpis": {
                "saved_total": saved_total,
                "submissions_total": submissions_total,
                "draft": draft_count,
                "needs_changes": needs_changes_count,
                "in_progress": in_progress_count,
                "published": published_count,
            },
            "submissions_by_status": by_status,
            "action_items": action_items,
            "action_items_total": len(action_candidates),
            "recent_saved": recent_saved,
            "saved_total": saved_total,
            "recent_activity": recent_activity,
        }
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    return router
