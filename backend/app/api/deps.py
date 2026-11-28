"""Shared API dependencies: authentication, tenant scoping, RBAC, rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import decode_token, password_fingerprint
from ..models import Organization, User

WRITE_ROLES = {"owner", "analyst", "demo"}


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    s = get_settings()
    token = request.cookies.get(s.cookie_name)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    payload = decode_token(token) if token else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user = db.get(User, int(payload["sub"]))
    if (user is None or not user.is_active or user.organization_id != payload.get("org")
            or payload.get("pv") != password_fingerprint(user.password_hash)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session no longer valid")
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


class RateLimiter:
    """Sliding-window in-memory limiter keyed by client IP. Suitable for a
    single instance; use a shared store (e.g. Redis) when scaling out."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        if get_settings().environment == "test":
            return
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests; slow down.")
        q.append(now)


auth_limiter = RateLimiter(get_settings().auth_rate_limit_per_minute)
