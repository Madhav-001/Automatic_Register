"""Admin authentication — session cookies backed by signed JWT-like tokens."""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.config import get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

_TOKEN_SEP = "|"


def _make_token(secret: str) -> str:
    """Create a simple signed session token: timestamp|signature"""
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode(), ts.encode(), hashlib.sha256).hexdigest()
    return f"{ts}{_TOKEN_SEP}{sig}"


def _verify_token(token: str, secret: str, max_age_seconds: int) -> bool:
    if not token:
        return False
    parts = token.split(_TOKEN_SEP)
    if len(parts) != 2:
        return False
    ts_str, sig = parts
    try:
        ts = int(ts_str)
    except ValueError:
        return False
    if time.time() - ts > max_age_seconds:
        return False
    expected = hmac.new(secret.encode(), ts_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _get_admin_cookie(request: Request) -> Optional[str]:
    return request.cookies.get("admin_session")


def require_admin(request: Request):
    """FastAPI dependency — raises 401 if not authenticated as admin."""
    settings = get_settings()
    token = _get_admin_cookie(request)
    max_age = settings.session_expire_hours * 3600
    if not token or not _verify_token(token, settings.secret_key, max_age):
        raise HTTPException(status_code=401, detail="Admin authentication required")


@router.post("/login")
def login(response: Response, password: str = Form(...)):
    settings = get_settings()
    expected_hash = settings.admin_password_hash
    provided_hash = hashlib.sha256(password.encode()).hexdigest()
    if not hmac.compare_digest(expected_hash, provided_hash):
        raise HTTPException(status_code=401, detail="Invalid password")

    token = _make_token(settings.secret_key)
    max_age = settings.session_expire_hours * 3600
    response.set_cookie(
        key="admin_session",
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
    )
    return {"success": True, "message": "Logged in"}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("admin_session")
    return {"success": True, "message": "Logged out"}


@router.get("/status")
def auth_status(request: Request):
    settings = get_settings()
    token = _get_admin_cookie(request)
    max_age = settings.session_expire_hours * 3600
    authenticated = bool(token and _verify_token(token, settings.secret_key, max_age))
    return {"authenticated": authenticated}
