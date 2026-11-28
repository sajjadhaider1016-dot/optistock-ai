import numpy as np
import pandas as pd
import pytest

from app.data.pipeline import DataValidationError, classify_demand, clean_transactions, detect_columns, read_table
from app.data.synthetic import SCENARIOS, generate
from app.optimization.lab import LabInput, run_lab
from app.optimization.milp import ProductInput, solve


def prod(pid, ip, rop, eoq, **kw):
    base = dict(product_id=pid, inventory_position=ip, reorder_point=rop, eoq=eoq, daily_demand=10,
                ordering_cost=20, holding_cost_annual=1, unit_cost=2, shortage_cost=3,
                unit_volume=0.01)
    base.update(kw)
    return ProductInput(**base)


def test_unconstrained_reproduces_order_up_to_target():
    res = solve([prod("a", 50, 100, 200), prod("b", 500, 100, 200)])
    q = {p["product_id"]: p["quantity"] for p in res["plans"]}
    assert q["a"] == 250 and q["b"] == 0
    assert res["status"] == "optimal"


def test_budget_respected_and_prioritises_high_penalty():
    ps = [prod("cheap_penalty", 0, 100, 100, shortage_cost=0.5),
          prod("high_penalty", 0, 100, 100, shortage_cost=10)]
    res = solve(ps, budget=300)
    assert res["totals"]["spend"] <= 300 + 1e-6
    q = {p["product_id"]: p["quantity"] for p in res["plans"]}
    assert q["high_penalty"] >= q["cheap_penalty"]
    assert res["totals"]["budget_binding"]


def test_capacity_pack_and_moq_respected():
    ps = [prod("a", 0, 100, 100, pack_size=12, moq=24, unit_volume=0.1),
          prod("b", 0, 100, 100, pack_size=5, unit_volume=0.1)]
    res = solve(ps, capacity=15)
    assert res["totals"]["volume"] <= 15 + 1e-9
    for p, inp in zip(res["plans"], ps):
        assert p["quantity"] % inp.pack_size == 0
        assert p["quantity"] == 0 or p["quantity"] >= inp.moq


def test_greedy_fallback_flagged(monkeypatch):
    import app.optimization.milp as m
    monkeypatch.setattr(m, "MAX_PRODUCTS", 1)
    res = m.solve([prod("a", 0, 100, 100), prod("b", 0, 100, 100)], budget=250)
    assert "Greedy" in res["method"] and res["totals"]["spend"] <= 250


def test_lab_constrained_eoq_and_curves():
    r = run_lab(LabInput(mean_daily=20, std_daily=6, lead_time_days=7, ordering_cost=50,
                         holding_cost_annual=2, shortage_cost=4, unit_cost=8, capacity_units=300,
                         simulate=True))
    a = r["analytic"]
    assert a["order_qty"] <= 300 - a["safety_stock"] + 1e-9
    assert "storage_capacity" in a["binding_constraints"]
    ss = [p["safety_stock"] for p in r["sensitivity"]["service_level"]]
    assert ss == sorted(ss)
    assert len(r["simulation"]["policies"]) == 4
    assert "SYNTHETIC" in r["simulation"]["demand_source"]


# ---------------------------------------------------------------- data pipeline

def raw_df():
    return pd.DataFrame({
        "InvoiceNo": ["1", "1", "2", "C3", "4", "5", "6", "7", "8", "9"],
        "StockCode": ["A", "A", "BX", "A", "BX", "POST", None, "A", "BX", "BX"],
        "Description": ["a", "a", "b", "a", "b", "postage", "x", "a", "b", "b"],
        "Quantity": ["5", "5", "3", "-2", "-1", "1", "4", "2", "7", "2"],
        "InvoiceDate": ["2024-01-01", "2024-01-01", "2024-01-01", "2024-01-02", "2024-01-02",
                        "2024-01-02", "2024-01-03", "2024-01-04", "not a date", "2024-01-03"],
        "UnitPrice": ["1.0", "1.0", "2.0", "1.0", "2.0", "5.0", "1.0", "0", "2.0", "2.0"],
        "CustomerID": ["c1"] * 10,
    })


def test_column_detection():
    m = detect_columns(list(raw_df().columns))
    assert m["sku"] == "StockCode" and m["date"] == "InvoiceDate" and m["price"] == "UnitPrice"


def test_cleaning_flags_every_issue_and_keeps_rows():
    r = clean_transactions(raw_df())
    flags = r.report["flag_counts"]
    assert r.report["rows_total"] == 10  # nothing silently dropped
    assert flags["duplicate"] == 1
    assert flags["cancellation"] == 1
    assert flags["negative_quantity"] == 1
    assert flags["non_product"] == 1
    assert flags["missing_sku"] == 1
    assert flags["invalid_price"] == 1
    assert flags["invalid_date"] == 1
    assert sum(flags.values()) == 10 and flags["ok"] == 3


def test_daily_aggregation_fills_zero_days():
    r = clean_transactions(raw_df())
    a = r.daily[r.daily["sku"] == "A"].sort_values("date")
    assert len(a) == r.report["date_range"]["days"]
    assert list(a["quantity"]) == [5.0, 0.0, 0.0]  # 01-01..01-03; A's 01-04 row has price 0


def test_reversed_sale_matching():
    df = pd.DataFrame({"InvoiceNo": ["1", "C2", "3"], "StockCode": ["Z", "Z", "Z"],
                       "Quantity": ["1000", "-1000", "4"],
                       "InvoiceDate": ["2024-01-01", "2024-01-01", "2024-01-02"],
                       "UnitPrice": ["1", "1", "1"], "CustomerID": ["k", "k", "k"]})
    r = clean_transactions(df)
    assert r.report["flag_counts"]["reversed_by_cancellation"] == 1
    assert r.daily["quantity"].sum() == 4


def test_missing_required_columns():
    with pytest.raises(DataValidationError):
        clean_transactions(pd.DataFrame({"foo": [1], "bar": [2]}))


def test_read_table_rejects_bad_types():
    with pytest.raises(DataValidationError):
        read_table(b"abc", "evil.exe")
    with pytest.raises(DataValidationError):
        read_table(b"", "x.csv")


def test_classify_demand():
    assert classify_demand(np.full(100, 10.0)) == "smooth"
    y = np.zeros(100)
    y[::5] = 3
    assert classify_demand(y) == "intermittent"
    assert classify_demand(np.zeros(10)) == "no_demand"


@pytest.mark.parametrize("sc", list(SCENARIOS))
def test_synthetic_scenarios_reproducible(sc):
    a, b = generate(sc, 200, seed=3), generate(sc, 200, seed=3)
    assert a.equals(b) and (a["quantity"] >= 0).all()
