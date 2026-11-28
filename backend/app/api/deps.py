"""Shared API dependencies: authentication, tenant scoping, RBAC."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import decode_token, password_fingerprint
from ..models import Organization, RevokedToken, User

WRITE_ROLES = {"owner", "analyst", "demo"}


def session_token(request: Request) -> str | None:
    token = request.cookies.get(get_settings().cookie_name)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    return token or None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = session_token(request)
    payload = decode_token(token) if token else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        user = None
    if (user is None or not user.is_active or user.organization_id != payload.get("org")
            or payload.get("pv") != password_fingerprint(user.password_hash)
            or payload.get("se", 0) != (user.session_epoch or 0)
            or (payload.get("jti") and db.get(RevokedToken, payload["jti"]) is not None)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session no longer valid")
    request.state.token_payload = payload
    return user


def get_org(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Organization:
    org = db.get(Organization, user.organization_id)
    if org is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Organization missing")
    return org


def require_writer(user: User = Depends(get_current_user)) -> User:
    if user.role not in WRITE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role is read-only")
    return user


def require_owner(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"owner", "demo"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the workspace owner can do this")
    return user
