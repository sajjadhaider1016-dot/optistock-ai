"""Database-backed rate limits and lockouts.

Kept in the database (not process memory) so limits hold across serverless
instances and restarts. Keys are HMAC hashes of the IP address or e-mail, so
the log never stores personal data in clear text, and events older than a
day are deleted.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import SecurityEvent
from .config import get_settings


def client_ip(request: Request) -> str:
    """Leftmost X-Forwarded-For entry (set by the hosting proxy), else the peer.
    A forged header can only move a client into its own bucket; per-account
    and global limits below do not depend on it."""
    xff = request.headers.get("x-forwarded-for", "")
    ip = xff.split(",")[0].strip() if xff else ""
    return (ip or (request.client.host if request.client else "unknown"))[:64]


def _key(value: str) -> str:
    secret = get_settings().secret_key.encode()
    return hmac.new(secret, value.strip().lower().encode(), hashlib.sha256).hexdigest()[:48]


def _since(seconds: int) -> datetime:
    return datetime.now(UTC) - timedelta(seconds=seconds)


def count(db: Session, kind: str, value: str, window_s: int) -> int:
    return db.scalar(select(func.count()).select_from(SecurityEvent).where(
        SecurityEvent.kind == kind, SecurityEvent.key == _key(value),
        SecurityEvent.created_at >= _since(window_s))) or 0


def count_kind(db: Session, kind: str, window_s: int) -> int:
    return db.scalar(select(func.count()).select_from(SecurityEvent).where(
        SecurityEvent.kind == kind, SecurityEvent.created_at >= _since(window_s))) or 0


def record(db: Session, kind: str, value: str) -> None:
    db.add(SecurityEvent(kind=kind, key=_key(value)))
    db.commit()


def enforce(db: Session, kind: str, value: str, limit: int, window_s: int,
            message: str = "Too many attempts. Please wait and try again.") -> None:
    """Raise 429 when ``value`` already has ``limit`` events of ``kind`` in the window."""
    if not get_settings().rate_limits_enabled:
        return
    if count(db, kind, value, window_s) >= limit:
        raise HTTPException(429, message, headers={"Retry-After": str(window_s)})


def hit(db: Session, kind: str, value: str, limit: int, window_s: int) -> None:
    """Enforce, then record this attempt."""
    enforce(db, kind, value, limit, window_s)
    if get_settings().rate_limits_enabled:
        record(db, kind, value)


def cleanup(db: Session) -> None:
    db.execute(delete(SecurityEvent).where(SecurityEvent.created_at < _since(86_400)))
    db.commit()
