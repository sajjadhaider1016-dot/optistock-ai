"""Security and privacy controls: lockouts, abuse limits, session revocation,
CSRF guard, headers, upload sniffing, password policy, data export and erasure."""

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import password_problem
from app.main import app, create_app
from app.models import Organization, SalesTransaction, SecurityEvent, User

PW = "Str0ng-Inventory9"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def limits_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limits_enabled", True)


def register(email, org="Acme Co"):
    c = TestClient(app)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "organization": org})
    assert r.status_code == 201, r.text
    return c


# ------------------------------------------------------------- password policy

@pytest.mark.parametrize("pw,ok", [
    ("Str0ng-Inventory9", True),
    ("short1A", False),
    ("alllowercase1", False),
    ("MyPassword2026", False),      # contains "password"
    ("Pakistan1234", False),        # common
    ("Aaaaaaaaaa11", False),        # repetitive
    ("Ahmedkhan2026x", False),      # contains e-mail name
])
def test_password_policy(pw, ok):
    assert (password_problem(pw, "ahmedkhan@example.com") is None) is ok


# ------------------------------------------------------------- brute force & abuse

def test_login_lockout_per_account(limits_on):
    register("victim@example.com")
    c = TestClient(app)
    for _ in range(10):
        assert c.post("/api/v1/auth/login", json={"email": "victim@example.com", "password": "Wrong-Pass99"}).status_code == 401
    # now locked, even with the right password, and even from a "different" IP
    r = TestClient(app).post("/api/v1/auth/login", json={"email": "victim@example.com", "password": PW},
                             headers={"X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    # other accounts are unaffected
    register("other@example.com")
    assert TestClient(app).post("/api/v1/auth/login", json={"email": "other@example.com", "password": PW}).status_code == 200


def test_security_log_stores_no_raw_identifiers(limits_on):
    TestClient(app).post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "Wrong-Pass99"})
    with SessionLocal() as db:
        keys = db.scalars(select(SecurityEvent.key)).all()
    assert keys and all("@" not in k and "nobody" not in k and "testclient" not in k for k in keys)


def test_demo_creation_is_rate_limited_and_capped(limits_on, monkeypatch):
    ip = {"X-Forwarded-For": "198.51.100.7"}
    for _ in range(15):
        assert TestClient(app).post("/api/v1/auth/demo", headers=ip).status_code == 200
    assert TestClient(app).post("/api/v1/auth/demo", headers=ip).status_code == 429
    monkeypatch.setattr(get_settings(), "max_active_demos", 15)
    r = TestClient(app).post("/api/v1/auth/demo", headers={"X-Forwarded-For": "198.51.100.8"})
    assert r.status_code == 503


def test_register_rate_limited_per_client(limits_on):
    ip = {"X-Forwarded-For": "192.0.2.50"}
    for i in range(10):
        TestClient(app).post("/api/v1/auth/register", headers=ip,
                             json={"email": f"u{i}@example.com", "password": PW, "organization": "Org"})
    r = TestClient(app).post("/api/v1/auth/register", headers=ip,
                             json={"email": "u99@example.com", "password": PW, "organization": "Org"})
    assert r.status_code == 429


# ------------------------------------------------------------- sessions

def test_logout_revokes_the_token_server_side():
    c = register("leaver@example.com")
    stolen = c.cookies.get("optistock_session")
    assert c.post("/api/v1/auth/logout").status_code == 200
    attacker = TestClient(app)
    attacker.cookies.set("optistock_session", stolen)
    assert attacker.get("/api/v1/auth/me").status_code == 401


def test_sign_out_everywhere():
    a = register("multi@example.com")
    b = TestClient(app)
    assert b.post("/api/v1/auth/login", json={"email": "multi@example.com", "password": PW}).status_code == 200
    assert a.post("/api/v1/auth/logout-all").status_code == 200
    assert a.get("/api/v1/auth/me").status_code == 401 and b.get("/api/v1/auth/me").status_code == 401
    c = TestClient(app)
    assert c.post("/api/v1/auth/login", json={"email": "multi@example.com", "password": PW}).status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 200


def test_forged_and_malformed_tokens_rejected():
    import jwt
    c = TestClient(app)
    forged = jwt.encode({"sub": "1", "org": 1, "typ": "session", "iat": 0, "exp": 9_999_999_999}, "guess", algorithm="HS256")
    c.cookies.set("optistock_session", forged)
    assert c.get("/api/v1/auth/me").status_code == 401
    none_alg = jwt.encode({"sub": "1", "org": 1}, None, algorithm="none") if hasattr(jwt, "encode") else "x"
    c.cookies.set("optistock_session", none_alg)
    assert c.get("/api/v1/auth/me").status_code == 401


# ------------------------------------------------------------- CSRF, headers, docs

def test_cross_site_writes_refused():
    c = register("csrf@example.com")
    evil = c.post("/api/v1/datasets/sample", json={"kind": "synthetic"}, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    same = c.post("/api/v1/datasets/sample", json={"kind": "synthetic"}, headers={"Origin": "http://testserver"})
    assert same.status_code == 201
    assert c.get("/api/v1/products", headers={"Origin": "https://evil.example"}).status_code == 200  # reads unaffected


def test_security_headers():
    r = TestClient(app).get("/api/v1/health")
    h = r.headers
    assert h["cache-control"] == "no-store"
    assert h["content-security-policy"].startswith("default-src 'none'")
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
    assert h["cross-origin-opener-policy"] == "same-origin"


def test_api_docs_hidden_in_production(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "environment", "production")
    monkeypatch.setattr(s, "expose_api_docs", False)
    prod = TestClient(create_app())
    assert prod.get("/docs").status_code == 404 and prod.get("/openapi.json").status_code == 404
    assert prod.get("/api/v1/health").headers.get("strict-transport-security")


# ------------------------------------------------------------- uploads

def test_upload_content_is_sniffed():
    c = register("upload@example.com")
    fake_xlsx = c.post("/api/v1/datasets/preview", files={"file": ("data.xlsx", io.BytesIO(b"not,excel\n1,2\n"), "application/octet-stream")})
    assert fake_xlsx.status_code == 422 and "Excel" in fake_xlsx.json()["error"]["message"]
    binary_csv = c.post("/api/v1/datasets/preview", files={"file": ("data.csv", io.BytesIO(b"MZ\x00\x00\x90binary"), "text/csv")})
    assert binary_csv.status_code == 422
    xls = c.post("/api/v1/datasets/preview", files={"file": ("old.xls", io.BytesIO(b"\xd0\xcf\x11\xe0"), "application/vnd.ms-excel")})
    assert xls.status_code == 422


# ------------------------------------------------------------- privacy rights

def test_export_contains_only_my_data():
    me = register("owner1@example.com", "Mine")
    me.post("/api/v1/datasets/sample", json={"kind": "synthetic"})
    them = register("owner2@example.com", "Theirs")
    them.post("/api/v1/datasets/sample", json={"kind": "synthetic"})
    r = me.get("/api/v1/auth/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    d = r.json()
    assert d["account"]["email"] == "owner1@example.com" and d["organization"]["name"] == "Mine"
    assert d["products"] and d["daily_sales"]
    assert "owner2@example.com" not in r.text and "Theirs" not in r.text
    assert "password" not in r.text.lower().replace("password_reset", "")


def test_delete_account_erases_everything():
    c = register("bye@example.com", "Goodbye Co")
    c.post("/api/v1/datasets/sample", json={"kind": "synthetic"})
    keep = register("stay@example.com", "Stays Co")
    keep.post("/api/v1/datasets/sample", json={"kind": "synthetic"})
    assert c.request("DELETE", "/api/v1/auth/account", json={"confirm": "nope", "password": PW}).status_code == 422
    assert c.request("DELETE", "/api/v1/auth/account", json={"confirm": "DELETE", "password": "Wrong-Pass99"}).status_code == 401
    with SessionLocal() as db:
        org_id = db.scalar(select(User.organization_id).where(User.email == "bye@example.com"))
    r = c.request("DELETE", "/api/v1/auth/account", json={"confirm": "DELETE", "password": PW})
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.get(Organization, org_id) is None
        assert db.scalar(select(User).where(User.email == "bye@example.com")) is None
        assert db.scalar(select(func.count()).select_from(SalesTransaction).where(SalesTransaction.organization_id == org_id)) == 0
        assert db.scalar(select(func.count()).select_from(SalesTransaction)) > 0  # the other tenant is untouched
    assert c.get("/api/v1/auth/me").status_code == 401
    assert TestClient(app).post("/api/v1/auth/login", json={"email": "bye@example.com", "password": PW}).status_code == 401
    assert keep.get("/api/v1/products").json()["total"] > 0


def test_demo_workspace_can_be_deleted_without_password():
    d = TestClient(app)
    d.post("/api/v1/auth/demo")
    assert d.request("DELETE", "/api/v1/auth/account", json={"confirm": "DELETE"}).status_code == 200
    assert d.get("/api/v1/auth/me").status_code == 401
