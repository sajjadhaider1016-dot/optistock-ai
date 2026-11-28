import numpy as np
import pytest

from app.inventory import formulas as F
from app.simulation.engine import SimConfig, compare_policies


def test_matches_normal_formula_on_iid_normal_demand():
    rng = np.random.default_rng(0)
    y = rng.normal(100, 20, 5000)
    emp, used, _ = F.protection_stock("empirical", 0.95, 9, 0, 20, 100, y - 100, None, seed=1)
    normal = F.safety_stock(F.z_value(0.95), 20, 9).value
    assert used == "empirical"
    assert emp == pytest.approx(normal, rel=0.08)


def test_lumpy_demand_needs_more_protection_than_normal_formula():
    rng = np.random.default_rng(3)
    y = np.where(rng.random(2000) < 0.3, rng.gamma(0.5, 80, 2000), 0.0)
    mu, sd = y.mean(), y.std(ddof=1)
    emp, _, _ = F.protection_stock("empirical", 0.95, 7, 0, sd, mu, y - mu, y, seed=1)
    normal = F.safety_stock(F.z_value(0.95), sd, 7).value
    assert emp > normal


def test_undershoot_term_constant_demand():
    y = np.full(400, 10.0)
    ss, _, _ = F.protection_stock("empirical", 0.95, 5, 0, 0.0, 10, y - 10, y, seed=2)
    # deviations are zero; only the undershoot U = 10·Uniform(0,1) remains → 95th pct ≈ 9.5
    assert 8.5 < ss <= 10.0


def test_lead_time_variability_increases_protection():
    rng = np.random.default_rng(5)
    y = rng.poisson(20, 1000).astype(float)
    a, _, _ = F.protection_stock("empirical", 0.95, 7, 0, y.std(), 20, y - 20, None, seed=1)
    b, _, _ = F.protection_stock("empirical", 0.95, 7, 3, y.std(), 20, y - 20, None, seed=1)
    assert b > a


def test_short_history_falls_back_to_normal():
    ss, used, warns = F.protection_stock("empirical", 0.95, 30, 0, 5, 10, np.ones(20), None)
    assert used == "normal" and warns


def test_reproducible_and_validated():
    y = np.random.default_rng(1).poisson(5, 300).astype(float)
    a = F.empirical_lead_time_quantile(y, 7, 2, 0.95, seed=4)
    b = F.empirical_lead_time_quantile(y, 7, 2, 0.95, seed=4)
    assert a.value == b.value
    with pytest.raises(F.InventoryInputError):
        F.protection_stock("magic", 0.95, 7, 0, 1, 1)


def test_empirical_method_improves_service_on_stationary_lumpy_demand():
    rng = np.random.default_rng(7)
    better = 0
    for rep in range(6):
        y = np.where(rng.random(730) < 0.55, np.round(rng.gamma(0.6, 60, 730)), 0.0)
        y[np.arange(730) % 7 == 5] = 0
        csl = {}
        for m in ("normal", "empirical"):
            cfg = SimConfig(lead_time_days=7, lead_time_std_days=2, service_level=0.95, ordering_cost=25,
                            holding_cost_annual=0.3, shortage_cost=0.8, safety_stock_method=m, seed=rep)
            r = compare_policies(y[:365], y[365:], cfg, ["traditional"], keep_trajectory=False)["results"][0]
            csl[m] = r.metrics["cycle_service_level"]
        better += csl["empirical"] >= csl["normal"]
    assert better >= 5
