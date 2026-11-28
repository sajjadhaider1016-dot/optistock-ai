"""Known-answer tests for the inventory mathematics."""

import math

import pytest

from app.inventory import formulas as F


def test_eoq_textbook():
    # D = 1000 units/yr, S = 10, H = 0.5  ->  sqrt(2*1000*10/0.5) = 200
    assert F.eoq(1000, 10, 0.5).value == pytest.approx(200.0)


def test_eoq_second_example():
    # D = 12,000, S = 75, H = 2.5 -> sqrt(720000) = 848.53
    assert F.eoq(12000, 75, 2.5).value == pytest.approx(848.528, rel=1e-5)


def test_eoq_zero_demand_is_zero_with_warning():
    r = F.eoq(0, 10, 1)
    assert r.value == 0 and r.warnings


def test_eoq_zero_holding_raises():
    with pytest.raises(F.InventoryInputError):
        F.eoq(100, 10, 0)


@pytest.mark.parametrize("bad", [(-1, 10, 1), (100, -5, 1), (100, 10, -1), (float("nan"), 1, 1)])
def test_eoq_invalid_inputs(bad):
    with pytest.raises(F.InventoryInputError):
        F.eoq(*bad)


def test_eoq_zero_ordering_cost_warns():
    r = F.eoq(100, 0, 1)
    assert r.value == 0 and r.warnings


@pytest.mark.parametrize("sl,z", [(0.90, 1.2816), (0.95, 1.6449), (0.975, 1.9600), (0.99, 2.3263)])
def test_z_values(sl, z):
    assert F.z_value(sl) == pytest.approx(z, abs=1e-4)


@pytest.mark.parametrize("sl", [0, 1, 1.2, -0.1])
def test_z_invalid(sl):
    with pytest.raises(F.InventoryInputError):
        F.z_value(sl)


def test_safety_stock_constant_lead_time():
    # z=1.6449, sigma=10, L=9 -> 1.6449*10*3 = 49.35
    assert F.safety_stock(F.z_value(0.95), 10, 9).value == pytest.approx(49.346, abs=1e-2)


def test_safety_stock_variable_lead_time():
    # sqrt(L*sd^2 + d^2*sL^2) = sqrt(4*25 + 400*1) = sqrt(500)
    z = 2.0
    assert F.safety_stock(z, 5, 4, lead_time_std_days=1, mean_daily=20).value == \
        pytest.approx(2 * math.sqrt(500))


def test_reorder_point_and_position():
    assert F.reorder_point(180, 49.35) == pytest.approx(229.35)
    assert F.inventory_position(100, 50, 20) == 130
    with pytest.raises(F.InventoryInputError):
        F.inventory_position(100, -1, 0)


def test_standard_normal_loss_known_values():
    assert F.standard_normal_loss(0) == pytest.approx(0.398942, abs=1e-6)
    assert F.standard_normal_loss(1.6449) == pytest.approx(0.02089, abs=1e-4)


def test_fill_rate_differs_from_cycle_service_level():
    z = F.z_value(0.95)
    beta = F.expected_fill_rate(order_qty=200, sigma_ltd=30, z=z)
    assert beta == pytest.approx(1 - 30 * F.standard_normal_loss(z) / 200)
    assert beta != pytest.approx(0.95)


def test_expected_annual_cost_components():
    c = F.expected_annual_cost(annual_demand=1000, order_qty=200, ordering_cost=10,
                               holding_cost_annual=0.5, safety_stock_units=20, sigma_ltd=10,
                               z=1.0, shortage_cost_per_unit=2.0, unit_cost=3.0)
    assert c.ordering == pytest.approx(50)            # 5 orders × 10
    assert c.holding == pytest.approx(0.5 * (100 + 20))
    assert c.shortage == pytest.approx(2 * 5 * 10 * F.standard_normal_loss(1.0))
    assert c.purchase == pytest.approx(3000)
    assert c.total == pytest.approx(c.total_excl_purchase + 3000)


def test_eoq_minimises_cost_without_safety_stock():
    D, S, H = 5000, 40, 2
    q = F.eoq(D, S, H).value
    def tc(Q):
        return F.expected_annual_cost(D, Q, S, H, 0, 0, 0, 0).total_excl_purchase
    assert tc(q) < tc(q * 0.9) and tc(q) < tc(q * 1.1)
    # at EOQ ordering == holding (cycle stock)
    c = F.expected_annual_cost(D, q, S, H, 0, 0, 0, 0)
    assert c.ordering == pytest.approx(c.holding)


class TestRecommendOrder:
    def test_no_order_above_rop(self):
        d = F.recommend_order(300, 229, 200)
        assert d.quantity == 0 and not d.reorder_triggered

    def test_single_lot(self):
        d = F.recommend_order(150, 229, 200)
        assert d.quantity == 200 and d.reorder_triggered

    def test_multiple_lots_when_far_below(self):
        d = F.recommend_order(-300, 229, 200)  # backorders push IP negative
        assert d.quantity == 600  # 3 lots needed to exceed ROP: -300 + 600 = 300 > 229

    def test_moq_and_pack(self):
        d = F.recommend_order(150, 229, 40, moq=100, pack_size=24)
        assert d.quantity == 120  # 3*40=120 ≥ MOQ; ceil to pack of 24 -> 120
        d = F.recommend_order(150, 229, 30, moq=100, pack_size=24)
        assert d.quantity == 120 and "minimum_order_quantity" in d.binding_constraints

    def test_budget_cap(self):
        d = F.recommend_order(0, 100, 500, unit_cost=2, budget=300, pack_size=10)
        assert d.quantity == 150 and "budget" in d.binding_constraints

    def test_capacity_cap_and_moq_suppression(self):
        d = F.recommend_order(0, 100, 500, unit_volume=1, free_capacity=40, moq=50)
        assert d.quantity == 0
        assert any("MOQ" in w for w in d.warnings)


def test_json_serializer_drops_non_finite():
    from app.core.database import json_serializer
    assert json_serializer({"a": float("nan"), "b": [1.0, float("inf")], "c": 2}) == '{"a": null, "b": [1.0, null], "c": 2}'
