from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import (
    create_reset_token,
    create_token,
    decode_token,
    hash_password,
    password_fingerprint,
    verify_password,
)
from ..models import Dataset, Organization, User
from ..services.datasets import load_uci_sample
from ..services.email import email_configured, send_email
from .deps import auth_limiter, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("optistock.auth")

_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="", max_length=200)
    organization: str = Field(min_length=2, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    new_password: str = Field(min_length=10, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


def _user_out(u: User, org: Organization, db: Session | None = None) -> dict:
    ds = db.get(Dataset, org.active_dataset_id) if (db is not None and org.active_dataset_id) else None
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "organization": {"id": org.id, "name": org.name, "is_demo": org.is_demo,
                             "currency": org.currency,
                             "active_dataset_currency": ds.currency if ds else org.currency,
                             "active_dataset_id": org.active_dataset_id,
                             "purchasing_budget": org.purchasing_budget,
                             "storage_capacity": org.storage_capacity}}


def _set_cookie(resp: Response, token: str, max_age_min: int | None = None) -> None:
    s = get_settings()
    resp.set_cookie(s.cookie_name, token, httponly=True, secure=s.cookie_secure,
                    samesite=s.cookie_samesite,
                    max_age=(max_age_min or s.access_token_minutes) * 60, path="/")


def _password_ok(pw: str) -> bool:
    return any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)


@router.post("/register", status_code=201, dependencies=[Depends(auth_limiter)])
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    if not _password_ok(body.password):
        raise HTTPException(422, "Password must contain an uppercase letter and a digit")
    org = Organization(name=body.organization, currency="PKR")
    db.add(org)
    db.flush()
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password),
                role="owner", organization_id=org.id)
    db.add(user)
    db.commit()
    _set_cookie(response, create_token(user.id, org.id, user.role, password_hash=user.password_hash))
    return _user_out(user, org)


@router.post("/login", dependencies=[Depends(auth_limiter)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active or user.role == "demo":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    org = db.get(Organization, user.organization_id)
    _set_cookie(response, create_token(user.id, org.id, user.role, password_hash=user.password_hash))
    return _user_out(user, org)


@router.post("/demo", dependencies=[Depends(auth_limiter)])
def demo(response: Response, db: Session = Depends(get_db)):
    """Create an isolated, throw-away demo workspace preloaded with the public
    UCI sample. Each demo session gets its own organization, so it can never
    read another user's data. Expired demo workspaces are purged here."""
    purge_expired_demos(db)
    org = Organization(name="Demo workspace", is_demo=True, purchasing_budget=1500,
                       storage_capacity=15)
    db.add(org)
    db.flush()
    user = User(email=f"demo-{secrets.token_hex(6)}@demo.optistock.invalid", full_name="Demo user",
                password_hash=hash_password(secrets.token_urlsafe(24)), role="demo",
                organization_id=org.id)
    db.add(user)
    db.commit()
    load_uci_sample(db, org)
    ttl = get_settings().demo_ttl_hours * 60
    _set_cookie(response, create_token(user.id, org.id, user.role, minutes=ttl,
                                       password_hash=user.password_hash), ttl)
    return _user_out(user, org)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(get_settings().cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_out(user, db.get(Organization, user.organization_id), db)


@router.post("/change-password", dependencies=[Depends(auth_limiter)])
def change_password(body: ChangePasswordIn, response: Response, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if user.role == "demo":
        raise HTTPException(403, "Demo accounts have no password")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "Current password is incorrect")
    if not _password_ok(body.new_password):
        raise HTTPException(422, "Password must contain an uppercase letter and a digit")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    # all other sessions are now invalid (fingerprint changed); keep this one signed in
    org = db.get(Organization, user.organization_id)
    _set_cookie(response, create_token(user.id, org.id, user.role, password_hash=user.password_hash))
    return {"ok": True}


GENERIC_FORGOT = {"ok": True, "message": "If an account exists for this e-mail, a reset link has been sent."}


@router.post("/forgot-password", status_code=202, dependencies=[Depends(auth_limiter)])
def forgot_password(body: ForgotIn, db: Session = Depends(get_db)):
    """Always returns the same response so the endpoint cannot be used to discover accounts."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active and user.role != "demo":
        token = create_reset_token(user.id, user.password_hash)
        link = f"{get_settings().app_url.rstrip('/')}/reset-password?token={token}"
        sent = send_email(user.email, "Reset your OptiStock AI password",
                          f"Use this link within 30 minutes to choose a new password:\n\n{link}\n\n"
                          "If you did not request this, ignore this e-mail.")
        if not sent:
            if get_settings().is_production:
                log.error("password reset requested but SMTP is not configured")
            else:
                log.warning("DEV ONLY (SMTP not configured) password reset link for user %s: %s", user.id, link)
    return GENERIC_FORGOT


@router.post("/reset-password", dependencies=[Depends(auth_limiter)])
def reset_password(body: ResetIn, db: Session = Depends(get_db)):
    data = decode_token(body.token, typ="reset")
    user = db.get(User, int(data["sub"])) if data else None
    if not user or data.get("pv") != password_fingerprint(user.password_hash):
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    if not _password_ok(body.new_password):
        raise HTTPException(422, "Password must contain an uppercase letter and a digit")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.get("/capabilities")
def capabilities():
    return {"password_reset_email": email_configured()}


def purge_expired_demos(db: Session) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=get_settings().demo_ttl_hours)
    res = db.execute(delete(Organization).where(Organization.is_demo.is_(True),
                                                Organization.created_at < cutoff))
    db.commit()
    return res.rowcount or 0
