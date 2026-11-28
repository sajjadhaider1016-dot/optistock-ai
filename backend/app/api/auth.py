from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import create_token, hash_password, verify_password
from ..models import Organization, User
from ..services.datasets import load_uci_sample
from .deps import auth_limiter, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="", max_length=200)
    organization: str = Field(min_length=2, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


def _user_out(u: User, org: Organization) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "organization": {"id": org.id, "name": org.name, "is_demo": org.is_demo,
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
    org = Organization(name=body.organization)
    db.add(org)
    db.flush()
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password),
                role="owner", organization_id=org.id)
    db.add(user)
    db.commit()
    _set_cookie(response, create_token(user.id, org.id, user.role))
    return _user_out(user, org)


@router.post("/login", dependencies=[Depends(auth_limiter)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active or user.role == "demo":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    org = db.get(Organization, user.organization_id)
    _set_cookie(response, create_token(user.id, org.id, user.role))
    return _user_out(user, org)


@router.post("/demo", dependencies=[Depends(auth_limiter)])
def demo(response: Response, db: Session = Depends(get_db)):
    """Create an isolated, throw-away demo workspace preloaded with the public
    UCI sample. Each demo session gets its own organization, so it can never
    read another user's data."""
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
    _set_cookie(response, create_token(user.id, org.id, user.role, minutes=ttl), ttl)
    return _user_out(user, org)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(get_settings().cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_out(user, db.get(Organization, user.organization_id))


@router.post("/change-password", dependencies=[Depends(auth_limiter)])
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if user.role == "demo":
        raise HTTPException(403, "Demo accounts have no password")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "Current password is incorrect")
    if not _password_ok(body.new_password):
        raise HTTPException(422, "Password must contain an uppercase letter and a digit")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}
