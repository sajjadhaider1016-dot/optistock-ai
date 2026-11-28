import numpy as np
import pytest

from app.simulation.engine import SimConfig, compare_policies, sample_lead_times, simulate


def cfg(**kw):
    base = dict(lead_time_days=3, service_level=0.95, ordering_cost=10, holding_cost_annual=36.5,
                shortage_cost=5, unit_cost=1, initial_inventory=50, forecaster="moving_average")
    base.update(kw)
    return SimConfig(**base)


def test_deterministic_hand_calculated_case():
    """Constant demand 10/day, no orders possible (huge ROP never reached by a 1-day test)."""
    train = np.full(100, 10.0)
    test = np.full(3, 10.0)
    c = cfg(initial_inventory=25)
    r = simulate(train, test, "traditional", c)
    # Day0: 25-10=15, Day1: 5, Day2: 0 with 5 short. Holding: (15+5+0)*0.1 = 2.0
    m = r.metrics
    assert m["fulfilled_demand"] == 25 and m["unmet_demand"] == 5
    assert m["holding_cost"] == pytest.approx(2.0)
    assert m["shortage_cost"] == pytest.approx(25)
    assert m["fill_rate"] == pytest.approx(25 / 30)
    assert m["stockout_days"] == 1


def test_orders_arrive_after_lead_time():
    train = np.full(100, 10.0)
    test = np.full(20, 10.0)
    r = simulate(train, test, "traditional", cfg(initial_inventory=40, lead_time_days=3))
    t = r.trajectory
    first = next(d for d in t if d["order_qty"] > 0)
    arrival_day = first["day"] + 1 + 3
    assert t[arrival_day]["arrived"] == first["order_qty"]
    assert all(t[d]["arrived"] == 0 for d in range(first["day"] + 1, arrival_day))


def test_inventory_balance_identity():
    rng = np.random.default_rng(3)
    train, test = rng.poisson(15, 200).astype(float), rng.poisson(15, 150).astype(float)
    for pol in ("baseline", "traditional", "rolling_traditional", "forecast_driven"):
        r = simulate(train, test, pol, cfg(initial_inventory=100))
        m = r.metrics
        received = sum(d["arrived"] for d in r.trajectory)
        assert m["ending_inventory"] == pytest.approx(100 + received - m["fulfilled_demand"])
        assert m["fulfilled_demand"] + m["unmet_demand"] == pytest.approx(m["total_demand"])
        assert m["total_cost"] == pytest.approx(m["ordering_cost"] + m["holding_cost"] + m["shortage_cost"])


def test_backorder_mode_serves_backlog():
    train = np.full(100, 10.0)
    test = np.full(30, 10.0)
    r = simulate(train, test, "traditional", cfg(initial_inventory=0, unmet_mode="backorder"))
    assert any(d["backlog"] > 0 for d in r.trajectory)
    assert r.trajectory[-1]["backlog"] < max(d["backlog"] for d in r.trajectory)


def test_comparison_is_reproducible_and_fair():
    rng = np.random.default_rng(5)
    train, test = rng.poisson(20, 200).astype(float), rng.poisson(20, 120).astype(float)
    c = cfg(lead_time_std_days=2, initial_inventory=None, seed=9)
    a = compare_policies(train, test, c)
    b = compare_policies(train, test, c)
    for ra, rb in zip(a["results"], b["results"]):
        assert ra.metrics == rb.metrics
    # identical demand and initial inventory across policies
    inits = {r.metrics["initial_inventory"] for r in a["results"]}
    demand = {r.metrics["total_demand"] for r in a["results"]}
    assert len(inits) == 1 and len(demand) == 1
    assert a["lead_time_draws"] == b["lead_time_draws"]


def test_lead_time_sampling_seeded_and_positive():
    c = cfg(lead_time_std_days=5, lead_time_days=2, seed=1)
    x, y = sample_lead_times(500, c), sample_lead_times(500, c)
    assert np.array_equal(x, y) and x.min() >= 1


def test_higher_service_level_increases_traditional_fill_rate():
    rng = np.random.default_rng(11)
    train, test = rng.poisson(20, 300).astype(float), rng.poisson(20, 300).astype(float)
    lo = simulate(train, test, "traditional", cfg(service_level=0.80, initial_inventory=150))
    hi = simulate(train, test, "traditional", cfg(service_level=0.99, initial_inventory=150))
    assert hi.metrics["fill_rate"] >= lo.metrics["fill_rate"]
    assert hi.metrics["average_inventory"] > lo.metrics["average_inventory"]


def test_dynamic_policy_uses_no_future_data():
    """Altering demand after day k must not change decisions made up to day k."""
    rng = np.random.default_rng(2)
    train, test = rng.poisson(20, 200).astype(float), rng.poisson(20, 100).astype(float)
    test2 = test.copy()
    test2[60:] *= 5
    a = simulate(train, test, "forecast_driven", cfg(initial_inventory=100))
    b = simulate(train, test2, "forecast_driven", cfg(initial_inventory=100))
    for d in range(59):
        assert a.trajectory[d]["order_qty"] == b.trajectory[d]["order_qty"]


@pytest.mark.parametrize("bad", [dict(lead_time_days=0), dict(service_level=1.0),
                                 dict(holding_cost_annual=0), dict(unmet_mode="x"),
                                 dict(ordering_cost=-1)])
def test_config_validation(bad):
    with pytest.raises(ValueError):
        cfg(**bad).validate()
