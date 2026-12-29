"""Browser-private workspaces for the single-worker HTTPS demonstration."""
import asyncio
import os
import secrets
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from src.web.auth import COOKIE_NAME

WORKSPACE_COOKIE = "__Host-career-workspace"
LIFETIME = 3600
LOCAL = ("app_users", "app_sessions", "app_saved_jobs", "job_submissions", "review_decisions")
SHARED = ("jobs_raw", "jobs_clean", "duplicate_candidates", "auto_clusters",
          "company_analytics", "canonical_mapping", "review_publication")
current = ContextVar("demo_slot", default=None)


@dataclass
class Slot:
    number: int
    key: str
    expires: float
    busy: int = 0


class WorkspaceDB:
    """Resolve collections on access, including inside FastAPI worker threads."""
    def __init__(self, main, lab):
        if lab.name != "career_demo" or main.name == lab.name:
            raise RuntimeError("A separate demonstration database is required")
        self.main, self.lab = main, lab
        self.slots = {}
        self.lock = asyncio.Lock()

    def __getattr__(self, name):
        slot = current.get()
        if slot is None:
            return getattr(self.main, name)
        if name in SHARED:
            return self.lab.client["tinix"][name]
        if name not in LOCAL:
            raise AttributeError(name)
        return self.lab[f"w{slot.number}_{name}"]

    def reset(self, number):
        for name in LOCAL:
            self.lab[f"w{number}_{name}"].delete_many({})

    async def reclaim(self):
        for key, slot in list(self.slots.items()):
            if slot.expires <= monotonic() and not slot.busy:
                await run_in_threadpool(self.reset, slot.number)
                del self.slots[key]

    def initialize(self):
        # Slot keys live only in this worker. Previous scratch data has no owner after restart.
        for name in self.lab.list_collection_names():
            if name in {f"w{i}_{kind}" for i in range(16) for kind in LOCAL}:
                self.lab[name].delete_many({})

    async def sweep(self):
        while True:
            await asyncio.sleep(60)
            async with self.lock:
                await self.reclaim()

    async def acquire(self, key, create=False):
        async with self.lock:
            slot = self.slots.get(key)
            if slot and slot.expires > monotonic():
                slot.busy += 1
                return slot
            if not create:
                return None
            await self.reclaim()
            used = {s.number for s in self.slots.values()}
            number = next((i for i in range(16) if i not in used), None)
            if number is None:
                raise HTTPException(503, "Các phòng thử đang bận. Vui lòng thử lại sau.")
            await run_in_threadpool(self.lab[f"w{number}_app_users"].create_index, "username", unique=True)
            await run_in_threadpool(self.lab[f"w{number}_app_saved_jobs"].create_index,
                                    [("user_id", 1), ("job_id", 1)], unique=True)
            slot = Slot(number, secrets.token_urlsafe(32), monotonic() + LIFETIME, 1)
            self.slots[slot.key] = slot
            return slot


def trusted_demo(request):
    state = request.app.state
    return (getattr(state, "workspaces", None) is not None
            and bool(state.demo_auth.proxy_token)
            and bool(os.getenv("CAREER_DEMO_HOST"))
            and secrets.compare_digest(request.headers.get("x-tinix-proxy", "").encode(), state.demo_auth.proxy_token.encode())
            and request.url.hostname == os.getenv("CAREER_DEMO_HOST")
            and request.headers.get("x-forwarded-proto") == "https"
            and state.demo_auth.secure_cookie(request))


class WorkspaceMiddleware:
    def __init__(self, app, db):
        self.app, self.db = app, db

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        req = Request(scope)
        mark = current.set(None)
        try:
            if req.cookies.get(COOKIE_NAME, "").startswith("lab."):
                slot = None
                if trusted_demo(req):
                    slot = await self.db.acquire(req.cookies.get(WORKSPACE_COOKIE))
                if not slot:
                    response = JSONResponse({"detail": "Phiên trải nghiệm đã hết hạn. Hãy đăng nhập lại."}, 401)
                    if req.method == "GET" and req.url.path in ("/", "/app", "/admin", "/research"):
                        response = RedirectResponse("/?login=1", 303)
                    req.app.state.demo_auth.clear_cookie(response, req)
                    return await response(scope, receive, send)
                current.set(slot)
                path = req.url.path.rstrip("/")
                if (path.startswith("/api/exports/") or
                    (req.method not in ("GET", "HEAD", "OPTIONS") and
                     not (path in ("/api/auth/logout", "/api/submissions") or
                          path.startswith(("/api/submissions/", "/api/saved-jobs/", "/api/pairs/"))))):
                    return await JSONResponse({"detail": "Thao tác này bị khóa trong chế độ trải nghiệm."}, 403)(scope, receive, send)
            await self.app(scope, receive, send)
        finally:
            slot = current.get()
            if slot:
                slot.busy -= 1
            current.reset(mark)
