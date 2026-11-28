"""API integration tests: auth, tenant isolation, end-to-end workflow."""

import io

import pytest
from fastapi.testclient import TestClient

from app.core.database import Base, engine
from app.main import app

PW = "Str0ng-Inventory9"


@pytest.fixture(scope="module", autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


def register(email, org="Acme"):
    c = TestClient(app)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "organization": org})
    assert r.status_code == 201, r.text
    return c


def test_health():
    r = TestClient(app).get("/api/v1/health")
    assert r.status_code == 200 and r.json()["database"] is True
    assert r.headers["x-content-type-options"] == "nosniff"


def test_auth_required():
    c = TestClient(app)
    for path in ("/api/v1/products", "/api/v1/datasets", "/api/v1/inventory/summary",
                 "/api/v1/simulation/runs", "/api/v1/forecasting/runs"):
        assert c.get(path).status_code == 401


def test_register_login_logout_flow():
    c = register("alice@example.com")
    assert c.get("/api/v1/auth/me").json()["email"] == "alice@example.com"
    # duplicate
    r = TestClient(app).post("/api/v1/auth/register",
                             json={"email": "alice@example.com", "password": PW, "organization": "XY"})
    assert r.status_code == 409
    c.post("/api/v1/auth/logout")
    c.cookies.clear()
    assert c.get("/api/v1/auth/me").status_code == 401
    bad = c.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "wrong"})
    assert bad.status_code == 401
    ok = c.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": PW})
    assert ok.status_code == 200
    assert "httponly" in ok.headers["set-cookie"].lower()


def test_weak_password_rejected():
    r = TestClient(app).post("/api/v1/auth/register",
                             json={"email": "w@example.com", "password": "alllowercase1",
                                   "organization": "WW"})
    assert r.status_code == 422


def test_tampered_token_rejected():
    c = TestClient(app)
    c.cookies.set("optistock_session", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.bad")
    assert c.get("/api/v1/auth/me").status_code == 401


@pytest.fixture(scope="module")
def owner():
    c = register("owner@example.com", "Owner Co")
    r = c.post("/api/v1/datasets/sample", json={"kind": "uci"})
    assert r.status_code == 201, r.text
    return c


def test_end_to_end_workflow(owner):
    c = owner
    ds = c.get("/api/v1/datasets").json()["items"]
    assert ds and ds[0]["is_active"] and ds[0]["source"] == "public_uci"
    prods = c.get("/api/v1/products?page_size=5").json()
    assert prods["total"] == 60 and len(prods["items"]) == 5
    pid = prods["items"][0]["id"]

    s = c.get("/api/v1/inventory/summary").json()
    assert s["kpis"]["total_products"] == 60
    assert s["kpis"]["inventory_is_assumed"] is True

    f = c.post("/api/v1/forecasting/run", json={"product_id": pid, "model": "ses", "horizon": 30})
    assert f.status_code == 201, f.text
    fj = f.json()
    assert len(fj["forecast"]) == 30 and fj["evaluation"]["metrics"]["mae"] is not None
    csv = c.get(f"/api/v1/forecasting/runs/{fj['run_id']}/export.csv")
    assert csv.status_code == 200 and csv.text.startswith("date,model")

    cmp_ = c.post("/api/v1/forecasting/compare",
                  json={"product_id": pid, "horizon": 14, "models": ["naive", "ses"]}).json()
    assert {r["model"] for r in cmp_["items"]} == {"naive", "ses"}

    plan = c.get(f"/api/v1/inventory/products/{pid}/plan?method=historical").json()
    assert plan["reorder_point"] == pytest.approx(plan["lead_time_demand"] + plan["safety_stock"])
    recs = c.get("/api/v1/inventory/recommendations?method=forecast").json()["items"]
    assert len(recs) == 60
    assert c.get("/api/v1/inventory/recommendations/export.csv").status_code == 200

    opt = c.post("/api/v1/optimization/plan", json={"budget": 500, "capacity": 5})
    assert opt.status_code == 201, opt.text
    oj = opt.json()
    assert oj["totals"]["spend"] <= 500 + 1e-6 and oj["totals"]["volume"] <= 5 + 1e-9
    assert c.get(f"/api/v1/optimization/runs/{oj['run_id']}/export.csv").status_code == 200

    lab = c.post("/api/v1/optimization/lab", json={"product_id": pid, "service_level": 0.97})
    assert lab.status_code == 200, lab.text
    assert len(lab.json()["simulation"]["policies"]) == 4

    sim = c.post("/api/v1/simulation/run", json={"product_id": pid, "lead_time_std_days": 2})
    assert sim.status_code == 201, sim.text
    sj = sim.json()
    assert {p["policy"] for p in sj["policies"]} == {"baseline", "traditional", "rolling_traditional",
                                                     "forecast_driven"}
    assert len({p["metrics"]["total_demand"] for p in sj["policies"]}) == 1
    assert c.get(f"/api/v1/simulation/runs/{sj['run_id']}/export.csv").status_code == 200

    syn = c.post("/api/v1/simulation/run", json={"scenario": "seasonal"})
    assert syn.status_code == 201 and syn.json()["demand_source"] == "synthetic"


def test_product_update_validation(owner):
    pid = owner.get("/api/v1/products?page_size=1").json()["items"][0]["id"]
    assert owner.patch(f"/api/v1/products/{pid}", json={"service_level": 1.5}).status_code == 422
    r = owner.patch(f"/api/v1/products/{pid}", json={"lead_time_days": 10, "moq": 24})
    assert r.status_code == 200 and r.json()["params_assumed"] is False
    assert owner.put(f"/api/v1/products/{pid}/inventory", json={"on_hand": 120}).status_code == 200
    po = owner.post(f"/api/v1/products/{pid}/purchase-orders", json={"quantity": 50})
    assert po.status_code == 201
    plan = owner.get(f"/api/v1/inventory/products/{pid}/plan").json()
    assert plan["on_hand"] == 120 and plan["on_order"] == 50
    assert plan["inventory_position"] == 170


def test_tenant_isolation(owner):
    pid = owner.get("/api/v1/products?page_size=1").json()["items"][0]["id"]
    ds_id = owner.get("/api/v1/datasets").json()["items"][0]["id"]
    other = register("mallory@example.com", "Other Co")
    assert other.get(f"/api/v1/products/{pid}").status_code == 404
    assert other.get(f"/api/v1/products/{pid}/series").status_code == 404
    assert other.get(f"/api/v1/datasets/{ds_id}").status_code == 404
    assert other.patch(f"/api/v1/products/{pid}", json={"moq": 1}).status_code == 404
    assert other.post("/api/v1/forecasting/run", json={"product_id": pid}).status_code == 404
    assert other.post("/api/v1/simulation/run", json={"product_id": pid}).status_code == 404
    assert other.get("/api/v1/products").json()["total"] == 0
    assert other.delete(f"/api/v1/datasets/{ds_id}").status_code == 404


def test_upload_preview_and_import(owner):
    from app.data.synthetic import synthetic_transactions
    df = synthetic_transactions(n_products=3, days=200)
    data = df.to_csv(index=False).encode()
    r = owner.post("/api/v1/datasets/preview", files={"file": ("sales.csv", io.BytesIO(data), "text/csv")})
    assert r.status_code == 200 and r.json()["detected_mapping"]["sku"] == "StockCode"
    r = owner.post("/api/v1/datasets/upload", files={"file": ("../../etc/sales.csv", io.BytesIO(data), "text/csv")},
                   data={"name": "My upload"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["filename"] == "sales.csv" and j["n_products"] == 3
    assert j["quality_report"]["rows_total"] == len(df)
    bad = owner.post("/api/v1/datasets/upload", files={"file": ("x.exe", io.BytesIO(b"MZ"), "application/octet-stream")})
    assert bad.status_code == 422


def test_demo_mode_is_isolated():
    d1, d2 = TestClient(app), TestClient(app)
    a = d1.post("/api/v1/auth/demo").json()
    b = d2.post("/api/v1/auth/demo").json()
    assert a["organization"]["id"] != b["organization"]["id"] and a["role"] == "demo"
    pid = d1.get("/api/v1/products?page_size=1").json()["items"][0]["id"]
    assert d2.get(f"/api/v1/products/{pid}").status_code == 404


def test_validation_errors_are_structured(owner):
    r = owner.post("/api/v1/forecasting/run", json={"product_id": 1, "horizon": 9999})
    assert r.status_code == 422 and r.json()["error"]["message"] == "Validation failed"
    r = owner.post("/api/v1/forecasting/run", json={"product_id": 1, "model": "magic"})
    assert r.status_code == 422


def test_experiment_path_traversal_blocked(owner):
    assert owner.get("/api/v1/experiments/..%2F..%2Fsecret").status_code in (404, 422)
    assert owner.get("/api/v1/experiments/does_not_exist").status_code == 404


def test_bulk_parameter_import(owner):
    t = owner.get("/api/v1/products/parameters/template.csv")
    assert t.status_code == 200
    header, first = t.text.splitlines()[:2]
    assert header.startswith("sku,description,on_hand")
    sku = first.split(",")[0]
    good = f"sku,on_hand,lead_time_days,pack_size,service_level\n{sku},250,12,6,97.5\nNOPE,1,1,1,95\n"
    dry = owner.post("/api/v1/products/parameters/import", files={"file": ("p.csv", io.BytesIO(good.encode()), "text/csv")},
                     data={"dry_run": "true"}).json()
    assert dry["applied"] is False and dry["valid_rows"] == 1 and dry["unknown_skus"] == ["NOPE"]
    r = owner.post("/api/v1/products/parameters/import", files={"file": ("p.csv", io.BytesIO(good.encode()), "text/csv")}).json()
    assert r["applied"] and r["updated"] == 1
    pid = next(p["id"] for p in owner.get("/api/v1/products?page_size=200").json()["items"] if p["sku"] == sku)
    prod = owner.get(f"/api/v1/products/{pid}").json()
    assert prod["lead_time_days"] == 12 and prod["pack_size"] == 6 and prod["service_level"] == 0.975
    assert prod["inventory"]["on_hand"] == 250 and prod["inventory"]["is_assumed"] is False
    assert prod["params_assumed"] is False
    bad = f"sku,lead_time_days,pack_size\n{sku},0,2.5\n"
    b = owner.post("/api/v1/products/parameters/import", files={"file": ("p.csv", io.BytesIO(bad.encode()), "text/csv")}).json()
    assert b["applied"] is False and b["error_count"] == 2
    assert owner.get(f"/api/v1/products/{pid}").json()["lead_time_days"] == 12  # nothing partially applied
    missing = owner.post("/api/v1/products/parameters/import", files={"file": ("p.csv", io.BytesIO(b"foo\n1\n"), "text/csv")})
    assert missing.status_code == 422


def test_password_reset_flow_and_session_invalidation(monkeypatch):
    import app.api.auth as auth_mod
    sent = {}
    monkeypatch.setattr(auth_mod, "send_email", lambda to, subj, body: sent.update(to=to, body=body) or True)
    c = register("reset@example.com", "Reset Co")
    other_session = TestClient(app)
    other_session.post("/api/v1/auth/login", json={"email": "reset@example.com", "password": PW})
    assert other_session.get("/api/v1/auth/me").status_code == 200
    # unknown e-mail gets the identical response
    a = TestClient(app).post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    b = TestClient(app).post("/api/v1/auth/forgot-password", json={"email": "reset@example.com"})
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    token = sent["body"].split("token=")[1].split()[0]
    assert TestClient(app).post("/api/v1/auth/reset-password", json={"token": token, "new_password": "weakpassword"}).status_code == 422
    ok = TestClient(app).post("/api/v1/auth/reset-password", json={"token": token, "new_password": "N3w-Inventory77"})
    assert ok.status_code == 200
    # single use: same token now invalid; old sessions revoked; new password works
    assert TestClient(app).post("/api/v1/auth/reset-password", json={"token": token, "new_password": "An0ther-Stock88"}).status_code == 400
    assert other_session.get("/api/v1/auth/me").status_code == 401
    assert c.get("/api/v1/auth/me").status_code == 401
    assert TestClient(app).post("/api/v1/auth/login", json={"email": "reset@example.com", "password": "N3w-Inventory77"}).status_code == 200
    # session tokens cannot be used as reset tokens and vice versa
    assert TestClient(app).post("/api/v1/auth/reset-password", json={"token": "x" * 20, "new_password": "N3w-Inventory77"}).status_code == 400


def test_expired_demo_workspaces_are_purged():
    from datetime import UTC, datetime, timedelta

    from app.api.auth import purge_expired_demos
    from app.core.database import SessionLocal
    from app.models import Organization
    db = SessionLocal()
    old = Organization(name="old demo", is_demo=True, created_at=datetime.now(UTC) - timedelta(days=3))
    keep = Organization(name="real org", is_demo=False, created_at=datetime.now(UTC) - timedelta(days=30))
    db.add_all([old, keep])
    db.commit()
    old_id, keep_id = old.id, keep.id
    assert purge_expired_demos(db) >= 1
    assert db.get(Organization, old_id) is None and db.get(Organization, keep_id) is not None
    db.close()


def test_experiments_listed_newest_first_by_recorded_timestamp():
    items = TestClient(app).get("/api/v1/experiments").json()["items"]
    stamps = [e["timestamp"] for e in items]
    assert stamps == sorted(stamps, reverse=True)
    assert items[0]["id"] == "benchmark_uci_top50_v3"


def test_health_supports_head_for_uptime_monitors():
    assert TestClient(app).head("/api/v1/health").status_code == 200


def test_currency_follows_the_dataset():
    from app.data.synthetic import synthetic_transactions
    c = register("rupee@example.com", "Multan Traders")
    me = c.get("/api/v1/auth/me").json()
    assert me["organization"]["currency"] == "PKR"
    data = synthetic_transactions(n_products=2, days=150).to_csv(index=False).encode()
    up = c.post("/api/v1/datasets/upload", files={"file": ("s.csv", io.BytesIO(data), "text/csv")}).json()
    assert up["currency"] == "PKR"
    assert "PKR 2,000" in up["quality_report"]["assumptions"]["ordering_cost"]
    p = c.get("/api/v1/products?page_size=1").json()["items"][0]
    assert p["ordering_cost"] == 2000
    assert c.get("/api/v1/auth/me").json()["organization"]["active_dataset_currency"] == "PKR"
    uci = c.post("/api/v1/datasets/sample", json={"kind": "uci"}).json()
    assert uci["currency"] == "GBP"  # real UK prices are never relabelled
    assert c.get("/api/v1/auth/me").json()["organization"]["active_dataset_currency"] == "GBP"
    usd = c.post("/api/v1/datasets/upload", files={"file": ("s.csv", io.BytesIO(data), "text/csv")},
                 data={"currency": "USD"}).json()
    assert usd["currency"] == "USD"
    bad = c.post("/api/v1/datasets/upload", files={"file": ("s.csv", io.BytesIO(data), "text/csv")},
                 data={"currency": "XYZ"})
    assert bad.status_code == 422
