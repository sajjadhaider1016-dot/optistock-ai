"""Authentication, sessions and the user's privacy rights (export, erasure)."""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..core import throttle
from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import (
    create_reset_token,
    create_token,
    decode_token,
    hash_password,
    password_fingerprint,
    password_problem,
    verify_password,
)
from ..models import (
    Dataset,
    ForecastRun,
    InventoryRecord,
    OptimizationRun,
    Organization,
    Product,
    PurchaseOrder,
    RevokedToken,
    SalesTransaction,
    SimulationRun,
    User,
)
from ..services.datasets import load_uci_sample
from ..services.email import email_configured, send_email
from .deps import get_current_user, require_owner

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("optistock.auth")

_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")
HOUR, QUARTER = 3600, 900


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
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class DeleteAccountIn(BaseModel):
    confirm: str = Field(max_length=20)
    password: str = Field(default="", max_length=128)


def _user_out(u: User, org: Organization, db: Session | None = None) -> dict:
    ds = db.get(Dataset, org.active_dataset_id) if (db is not None and org.active_dataset_id) else None
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "organization": {"id": org.id, "name": org.name, "is_demo": org.is_demo,
                             "currency": org.currency,
                             "active_dataset_currency": ds.currency if ds else org.currency,
                             "active_dataset_id": org.active_dataset_id,
                             "purchasing_budget": org.purchasing_budget,
                             "storage_capacity": org.storage_capacity}}


def _set_cookie(resp: Response, user: User, org: Organization, minutes: int | None = None) -> None:
    s = get_settings()
    minutes = minutes or s.access_token_minutes
    token = create_token(user.id, org.id, user.role, minutes=minutes,
                         password_hash=user.password_hash, session_epoch=user.session_epoch or 0)
    resp.set_cookie(s.cookie_name, token, httponly=True, secure=s.cookie_secure,
                    samesite=s.cookie_samesite, max_age=minutes * 60, path="/")


def _clear_cookie(resp: Response) -> None:
    s = get_settings()
    resp.delete_cookie(s.cookie_name, path="/", secure=s.cookie_secure, httponly=True,
                       samesite=s.cookie_samesite)


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = throttle.client_ip(request)
    throttle.hit(db, "register_ip", ip, limit=10, window_s=HOUR)
    if get_settings().rate_limits_enabled and throttle.count_kind(db, "register_ip", HOUR) > 300:
        raise HTTPException(503, "Sign-ups are temporarily paused. Please try again later.")
    email = body.email.lower()
    problem = password_problem(body.password, email)
    if problem:
        raise HTTPException(422, problem)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    org = Organization(name=body.organization.strip(), currency="PKR")
    db.add(org)
    db.flush()
    user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password),
                role="owner", organization_id=org.id)
    db.add(user)
    db.commit()
    _set_cookie(response, user, org)
    return _user_out(user, org)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    ip = throttle.client_ip(request)
    # per-account lockout does not depend on the (spoofable) IP address
    throttle.enforce(db, "login_fail_email", email, limit=10, window_s=QUARTER,
                     message="Too many failed sign-in attempts for this account. Try again in 15 minutes.")
    throttle.hit(db, "login_ip", ip, limit=60, window_s=QUARTER)
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active or user.role == "demo":
        if get_settings().rate_limits_enabled:
            throttle.record(db, "login_fail_email", email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    org = db.get(Organization, user.organization_id)
    _set_cookie(response, user, org)
    return _user_out(user, org)


@router.post("/demo")
def demo(request: Request, response: Response, db: Session = Depends(get_db)):
    """Create an isolated, throw-away demo workspace preloaded with the public
    UCI sample. Each demo gets its own organization, so it can never read
    another user's data. Expired demos are purged; creation is rate-limited
    per client and capped globally so the database cannot be flooded."""
    s = get_settings()
    purge_expired_demos(db)
    throttle.cleanup(db)
    throttle.hit(db, "demo_ip", throttle.client_ip(request), limit=15, window_s=HOUR)
    if s.rate_limits_enabled:
        active = db.scalar(select(func.count()).select_from(Organization).where(Organization.is_demo.is_(True))) or 0
        if active >= s.max_active_demos:
            raise HTTPException(503, "The demo is busy right now. Please try again in a few minutes.")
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
    _set_cookie(response, user, org, minutes=s.demo_ttl_hours * 60)
    return _user_out(user, org)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """End this session on the server too: its token id is revoked until it expires."""
    from .deps import session_token
    token = session_token(request)
    payload = decode_token(token) if token else None
    if payload and payload.get("jti") and not db.get(RevokedToken, payload["jti"]):
        db.add(RevokedToken(jti=payload["jti"], expires_at=datetime.fromtimestamp(payload["exp"], UTC)))
        db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC)))
        db.commit()
    _clear_cookie(response)
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sign out of every device: all tokens issued so far stop working."""
    user.session_epoch = (user.session_epoch or 0) + 1
    db.commit()
    _clear_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_out(user, db.get(Organization, user.organization_id), db)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, response: Response, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if user.role == "demo":
        raise HTTPException(403, "Demo accounts have no password")
    throttle.enforce(db, "pwchange_fail", str(user.id), limit=10, window_s=QUARTER)
    if not verify_password(body.current_password, user.password_hash):
        if get_settings().rate_limits_enabled:
            throttle.record(db, "pwchange_fail", str(user.id))
        raise HTTPException(401, "Current password is incorrect")
    problem = password_problem(body.new_password, user.email)
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = hash_password(body.new_password)
    db.commit()
    # all other sessions are now invalid (fingerprint changed); keep this one signed in
    _set_cookie(response, user, db.get(Organization, user.organization_id))
    return {"ok": True}


GENERIC_FORGOT = {"ok": True, "message": "If an account exists for this e-mail, a reset link has been sent."}


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always returns the same response so the endpoint cannot be used to discover accounts."""
    throttle.hit(db, "forgot_ip", throttle.client_ip(request), limit=20, window_s=HOUR)
    email = body.email.lower()
    if get_settings().rate_limits_enabled and throttle.count(db, "forgot_email", email, HOUR) >= 3:
        return GENERIC_FORGOT  # silently stop mail-bombing one inbox
    if get_settings().rate_limits_enabled:
        throttle.record(db, "forgot_email", email)
    user = db.scalar(select(User).where(User.email == email))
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


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    throttle.hit(db, "reset_ip", throttle.client_ip(request), limit=20, window_s=HOUR)
    data = decode_token(body.token, typ="reset")
    try:
        user = db.get(User, int(data["sub"])) if data else None
    except (TypeError, ValueError):
        user = None
    if not user or data.get("pv") != password_fingerprint(user.password_hash):
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    problem = password_problem(body.new_password, user.email)
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = hash_password(body.new_password)
    user.session_epoch = (user.session_epoch or 0) + 1  # sign out everywhere after a reset
    db.commit()
    return {"ok": True}


@router.get("/capabilities")
def capabilities():
    s = get_settings()
    return {"password_reset_email": email_configured(), "max_upload_mb": s.max_upload_mb}


# --------------------------------------------------------------- privacy rights

@router.get("/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything stored about this account and its workspace, as one JSON file."""
    throttle.hit(db, "export_user", str(user.id), limit=10, window_s=HOUR)
    org = db.get(Organization, user.organization_id)
    oid = org.id

    def rows(model, *cols):
        return [{c: (getattr(r, c).isoformat() if hasattr(getattr(r, c), "isoformat") else getattr(r, c))
                 for c in cols} for r in db.scalars(select(model).where(model.organization_id == oid)).all()]

    products = db.scalars(select(Product).where(Product.organization_id == oid)).all()
    sku = {p.id: p.sku for p in products}
    sales = [{"sku": sku.get(pid), "date": d.isoformat(), "quantity": q, "revenue": rv}
             for pid, d, q, rv in db.execute(select(SalesTransaction.product_id, SalesTransaction.date,
                                                    SalesTransaction.quantity, SalesTransaction.revenue)
                                             .where(SalesTransaction.organization_id == oid)
                                             .order_by(SalesTransaction.product_id, SalesTransaction.date)).all()]
    data = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "account": {"email": user.email, "full_name": user.full_name, "role": user.role,
                    "created_at": user.created_at.isoformat() if user.created_at else None},
        "organization": {"name": org.name, "currency": org.currency, "is_demo": org.is_demo,
                         "purchasing_budget": org.purchasing_budget, "storage_capacity": org.storage_capacity},
        "datasets": rows(Dataset, "id", "name", "source", "filename", "currency", "start_date", "end_date",
                         "n_products", "quality_report", "column_mapping", "created_at"),
        "products": rows(Product, "id", "sku", "description", "unit_cost", "ordering_cost", "holding_rate_annual",
                         "shortage_cost", "lead_time_days", "lead_time_std_days", "moq", "pack_size",
                         "unit_volume", "service_level", "params_assumed"),
        "inventory_records": rows(InventoryRecord, "product_id", "as_of", "on_hand", "backorders", "is_assumed"),
        "purchase_orders": rows(PurchaseOrder, "product_id", "quantity", "order_date", "expected_arrival", "status"),
        "daily_sales": sales,
        "forecast_runs": rows(ForecastRun, "id", "product_id", "model", "horizon", "params", "summary", "created_at"),
        "optimization_runs": rows(OptimizationRun, "id", "params", "summary", "created_at"),
        "simulation_runs": rows(SimulationRun, "id", "product_id", "params", "summary", "created_at"),
        "not_stored": "Raw uploaded files and transaction lines (including any customer IDs) are processed in "
                      "memory and never stored; only daily totals per product and a quality summary are kept.",
    }
    return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="optistock-my-data.json"'})


@router.delete("/account")
def delete_account(body: DeleteAccountIn, response: Response, user: User = Depends(require_owner),
                   db: Session = Depends(get_db)):
    """Permanently erase the workspace: users, datasets, sales, runs and settings."""
    if body.confirm != "DELETE":
        raise HTTPException(422, 'Type DELETE to confirm')
    if user.role != "demo":
        throttle.enforce(db, "delete_fail", str(user.id), limit=5, window_s=QUARTER)
        if not verify_password(body.password, user.password_hash):
            if get_settings().rate_limits_enabled:
                throttle.record(db, "delete_fail", str(user.id))
            raise HTTPException(401, "Password is incorrect")
    org = db.get(Organization, user.organization_id)
    pids = select(Product.id).where(Product.organization_id == org.id)
    db.execute(delete(SalesTransaction).where(SalesTransaction.product_id.in_(pids)))
    # ON DELETE CASCADE removes users, datasets, products, inventory, orders and runs
    db.execute(delete(Organization).where(Organization.id == org.id))
    db.commit()
    _clear_cookie(response)
    return {"ok": True, "deleted": True}


def purge_expired_demos(db: Session) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=get_settings().demo_ttl_hours)
    res = db.execute(delete(Organization).where(Organization.is_demo.is_(True),
                                                Organization.created_at < cutoff))
    db.commit()
    return res.rowcount or 0
