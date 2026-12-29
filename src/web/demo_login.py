"""Local presentation accounts or browser-private HTTPS workspaces."""
from src.web.demo_workspace import current, trusted_demo
import os
import secrets
from datetime import datetime, timezone
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError
from src.web.auth import hash_password

DEMO_ROLES = {"viewer": "Người dùng", "reviewer": "Người rà soát", "publisher": "Người xuất bản", "admin": "Quản trị viên"}


def demo_available(request):
    if getattr(request.app.state, "workspaces", None) is not None:
        return trusted_demo(request)
    if os.getenv("TINIX_DEMO_LOGIN", "0") != "1":
        return False
    allowed = {"127.0.0.1", "::1"} | {v.strip() for v in os.getenv("TINIX_DEMO_ALLOWED_IPS", "").split(",") if v.strip()}
    return (request.url.hostname in {"localhost", "127.0.0.1", "::1"}
            and request.client is not None and request.client.host in allowed
            and not any(k.lower().startswith(("x-forwarded-", "x-tinix-proxy")) or k.lower() == "forwarded" for k in request.headers))


def demo_user(db, auth, request, role):
    if not demo_available(request):
        raise HTTPException(403, "Đăng nhập nhanh chỉ khả dụng trên máy trình diễn.")
    if not request.headers.get("origin"):
        raise HTTPException(403, "Thiếu nguồn yêu cầu đăng nhập.")
    auth.require_same_origin(request)
    if not isinstance(role, str) or role not in DEMO_ROLES:
        raise HTTPException(422, "Vai trò trình diễn không hợp lệ.")
    if trusted_demo(request) and current.get() is None:
        raise HTTPException(403, "Chưa có vùng thử riêng.")
    username = "demo_" + role
    user = db.app_users.find_one({"username": username})
    if user is None:
        now = datetime.now(timezone.utc)
        try:
            db.app_users.insert_one({"username": username, "display_name": "Demo · " + DEMO_ROLES[role],
                "role": role, "active": True, "demo_account": True,
                "password_hash": hash_password(secrets.token_urlsafe(32)), "created_at": now, "updated_at": now})
        except DuplicateKeyError:
            pass
        user = db.app_users.find_one({"username": username})
    if not user or not user.get("active") or user.get("demo_account") is not True or user.get("role") != role:
        raise HTTPException(403, "Tài khoản trình diễn không khả dụng.")
    return user
