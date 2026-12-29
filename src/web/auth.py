"""Password and server-side session helpers for the Tinix product API."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import OrderedDict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any, Callable
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request


PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128
SESSION_SECONDS = 8 * 60 * 60
COOKIE_NAME = "tinix_session"
COOKIE_SAMESITE = "lax"
ROLES = frozenset({"viewer", "reviewer", "publisher", "admin"})
_SCRYPT_N = 1 << 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 64 * 1024 * 1024


def normalize_username(value: str) -> str:
    return value.strip().casefold()


def validate_password(password: object) -> bool:
    return isinstance(password, str) and PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH


def hash_password(password: str) -> str:
    """Create a salted scrypt password hash suitable for app_users.password_hash."""
    if not validate_password(password):
        raise ValueError(f"password must contain {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N,
        _SCRYPT_R,
        _SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: object, encoded: object) -> bool:
    if not validate_password(password) or not isinstance(encoded, str):
        return False
    try:
        algorithm, n, r, p, salt_text, digest_text = encoded.split("$", 5)
        if algorithm != "scrypt" or (int(n), int(r), int(p)) != (_SCRYPT_N, _SCRYPT_R, _SCRYPT_P):
            return False
        salt = base64.b64decode(salt_text, validate=True)
        expected = base64.b64decode(digest_text, validate=True)
        if len(salt) != 16 or len(expected) != _SCRYPT_DKLEN:
            return False
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_SCRYPT_DKLEN,
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError, UnicodeError):
        return False
    return hmac.compare_digest(actual, expected)


def session_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class LoginLimiter:
    """Bounded process-local sliding window for single-worker deployments."""

    def __init__(self, limit: int = 8, window_seconds: int = 300, max_keys: int = 5000):
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._attempts: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def retry_after(self, username: str, now: float | None = None) -> int:
        instant = time.monotonic() if now is None else now
        with self._lock:
            attempts = self._attempts.get(username)
            if attempts is None:
                return 0
            while attempts and instant - attempts[0] >= self.window_seconds:
                attempts.popleft()
            if not attempts:
                self._attempts.pop(username, None)
                return 0
            self._attempts.move_to_end(username)
            if len(attempts) < self.limit:
                return 0
            return max(1, int(self.window_seconds - (instant - attempts[0])))

    def record_failure(self, username: str, now: float | None = None) -> None:
        instant = time.monotonic() if now is None else now
        with self._lock:
            attempts = self._attempts.setdefault(username, deque())
            while attempts and instant - attempts[0] >= self.window_seconds:
                attempts.popleft()
            attempts.append(instant)
            self._attempts.move_to_end(username)
            while len(self._attempts) > self.max_keys:
                self._attempts.popitem(last=False)

    def clear(self, username: str) -> None:
        with self._lock:
            self._attempts.pop(username, None)


class AuthService:
    def __init__(self, db: Any, proxy_token: str | None = None):
        self.db = db
        self.proxy_token = os.getenv("TINIX_PROXY_TOKEN", "") if proxy_token is None else proxy_token
        self.login_limiter = LoginLimiter()
        self.admin_lock = Lock()
        self.saved_jobs_lock = Lock()
        # Equalize the dominant password-hash work for unknown usernames.
        self._dummy_password_hash = hash_password("tinix-login-dummy-value")

    def secure_cookie(self, request: Request) -> bool:
        token = self.proxy_token
        supplied = request.headers.get("x-tinix-proxy", "")
        if token and supplied and hmac.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
            return request.headers.get("x-forwarded-proto", "").casefold() == "https"
        return request.url.scheme.casefold() == "https"

    def _cookie(self, response: Any, request: Request, token: str, max_age: int = SESSION_SECONDS) -> None:
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=max_age,
            httponly=True,
            secure=self.secure_cookie(request),
            samesite=COOKIE_SAMESITE,
            path="/",
        )

    def clear_cookie(self, response: Any, request: Request) -> None:
        response.delete_cookie(
            COOKIE_NAME,
            path="/",
            secure=self.secure_cookie(request),
            httponly=True,
            samesite=COOKIE_SAMESITE,
        )

    @staticmethod
    def user_payload(user: dict[str, Any]) -> dict[str, str]:
        return {
            "id": str(user["_id"]),
            "username": str(user["username"]),
            "display_name": str(user.get("display_name") or user["username"]),
            "role": str(user["role"]),
        }

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def resolve_session(self, request: Request) -> dict[str, Any] | None:
        token = request.cookies.get(COOKIE_NAME)
        if not token or len(token) > 128:
            return None
        try:
            token.encode("ascii")
        except UnicodeEncodeError:
            return None
        token_hash = session_token_hash(token)
        session = self.db.app_sessions.find_one({"_id": token_hash})
        if session is None:
            return None
        expires_at = session.get("expires_at")
        if not isinstance(expires_at, datetime) or self._utc(expires_at) <= datetime.now(timezone.utc):
            self.db.app_sessions.delete_one({"_id": token_hash})
            return None
        user = self.db.app_users.find_one({"_id": session.get("user_id")})
        if user is None or not user.get("active", False) or user.get("role") not in ROLES:
            self.db.app_sessions.delete_one({"_id": token_hash})
            return None
        return {
            **user,
            "_session_id": token_hash,
            "_csrf_token": session.get("csrf_token", ""),
            "_session_expires_at": expires_at,
        }

    def require_authenticated(self, request: Request) -> dict[str, Any]:
        user = self.resolve_session(request)
        if user is None:
            raise HTTPException(401, "Đăng nhập để tiếp tục.")
        return user

    def require_roles(self, *allowed_roles: str) -> Callable[..., Any]:
        allowed = frozenset(allowed_roles)

        def dependency(user: dict[str, Any] = Depends(self.require_authenticated)) -> dict[str, Any]:
            if user.get("role") not in allowed:
                raise HTTPException(403, "Tài khoản không có quyền thực hiện thao tác này.")
            return user

        return dependency

    def same_origin(self, request: Request) -> bool:
        origin = request.headers.get("origin", "")
        parsed = urlsplit(origin)
        host = request.headers.get("host", "")
        return not (
            parsed.scheme.casefold() not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.scheme.casefold() != ("https" if self.secure_cookie(request) else request.url.scheme.casefold())
            or parsed.netloc.casefold() != host.casefold()
        )

    def require_same_origin(self, request: Request) -> None:
        if not self.same_origin(request):
            raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")

    def require_write(self, request: Request, user: dict[str, Any]) -> None:
        self.require_same_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        expected = user.get("_csrf_token", "")
        if (
            not supplied
            or not expected
            or not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))
        ):
            raise HTTPException(403, "Mã bảo vệ yêu cầu không hợp lệ.")

    def verify_login(self, username: str, password: str) -> dict[str, Any] | None:
        user = self.db.app_users.find_one({"username": username})
        encoded = user.get("password_hash") if user else self._dummy_password_hash
        if not isinstance(encoded, str):
            encoded = self._dummy_password_hash
        verified = verify_password(password, encoded)
        if not verified or user is None or not user.get("active", False) or user.get("role") not in ROLES:
            return None
        return user

    def create_session(self, user_id: Any, workspace: bool = False) -> tuple[str, str]:
        token = ("lab." if workspace else "") + secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        self.db.app_sessions.insert_one(
            {
                "_id": session_token_hash(token),
                "user_id": user_id,
                "csrf_token": csrf_token,
                "created_at": now,
                "expires_at": now + timedelta(seconds=SESSION_SECONDS),
            }
        )
        return token, csrf_token
