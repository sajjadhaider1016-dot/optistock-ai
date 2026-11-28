"""Optimization Lab: single-product what-if analysis.

Analytic part — (s, Q) policy with normal lead-time demand:
  Q* = argmin TC(Q) subject to Q ≤ capacity − SS (peak stock ≈ SS + Q) and
       Q·c ≤ budget per order. TC(Q) is convex in Q, so the constrained
       optimum is EOQ clipped to the feasible interval.
Sensitivity — cost curves over Q, service level and lead time; a one-at-a-
  time ±25% tornado on every cost/lead-time/demand input.
Simulation — the three policies run on identical demand (product history, or
  a seeded synthetic negative-binomial series matching the mean/std).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta

import numpy as np

from ..inventory import formulas as F
from ..simulation.engine import SimConfig, compare_policies


@dataclass
class LabInput:
    mean_daily: float | None = None
    std_daily: float | None = None
    demand_multiplier: float = 1.0
    lead_time_days: float = 7
    lead_time_std_days: float = 0
    service_level: float = 0.95
    ordering_cost: float = 25
    holding_cost_annual: float = 1.0
    shortage_cost: float = 2.0
    unit_cost: float = 2.0
    capacity_units: float | None = None
    budget_per_order: float | None = None
    simulate: bool = True
    forecaster: str = "ses"
    safety_stock_method: str = "empirical"


def analytic(mu: float, sd: float, inp: LabInput, Q_override: float | None = None) -> dict:
    z = F.z_value(inp.service_level)
    L = inp.lead_time_days
    ss = F.safety_stock(z, sd, L, inp.lead_time_std_days, mu).value
    rop = F.reorder_point(mu * L, ss)
    annual = mu * F.DAYS_PER_YEAR
    eoq = F.eoq(annual, inp.ordering_cost, inp.holding_cost_annual).value
    q = eoq
    binding = []
    if inp.capacity_units is not None and q > inp.capacity_units - ss:
        q = max(inp.capacity_units - ss, 0.0)
        binding.append("storage_capacity")
    if inp.budget_per_order is not None and inp.unit_cost > 0 and q * inp.unit_cost > inp.budget_per_order:
        q = inp.budget_per_order / inp.unit_cost
        binding.append("budget_per_order")
    if Q_override is not None:
        q = Q_override
    sigma_L = F.lead_time_demand_sigma(sd, L, inp.lead_time_std_days, mu)
    cost = F.expected_annual_cost(annual, q, inp.ordering_cost, inp.holding_cost_annual, ss,
                                  sigma_L, z, inp.shortage_cost, inp.unit_cost)
    return {"z": z, "safety_stock": ss, "reorder_point": rop, "eoq": eoq, "order_qty": q,
            "binding_constraints": binding, "sigma_lead_time_demand": sigma_L,
            "expected_cycle_service_level": inp.service_level,
            "expected_fill_rate": F.expected_fill_rate(q, sigma_L, z),
            "orders_per_year": annual / q if q > 0 else 0.0,
            "average_inventory": q / 2 + ss, "annual_cost": cost.as_dict(),
            "feasible": q > 0 or annual == 0,
            "warnings": F.normality_warnings(mu, sd, L)}


def _curves(mu: float, sd: float, inp: LabInput, base: dict) -> dict:
    eoq = max(base["eoq"], 1e-6)
    qs = np.linspace(0.2 * eoq, 3 * eoq, 40)
    q_curve = []
    for q in qs:
        c = analytic(mu, sd, inp, Q_override=float(q))["annual_cost"]
        q_curve.append({"q": float(q), **{k: c[k] for k in ("ordering", "holding", "shortage",
                                                             "total_excl_purchase")}})
    sl_curve = []
    for sl in [0.80, 0.85, 0.90, 0.925, 0.95, 0.965, 0.975, 0.985, 0.99, 0.995, 0.999]:
        r = analytic(mu, sd, LabInput(**{**asdict(inp), "service_level": sl}),
                     Q_override=base["order_qty"])
        sl_curve.append({"service_level": sl, "safety_stock": r["safety_stock"],
                         "total_cost": r["annual_cost"]["total_excl_purchase"],
                         "holding_cost": r["annual_cost"]["holding"],
                         "fill_rate": r["expected_fill_rate"],
                         "inventory_investment": r["average_inventory"] * inp.unit_cost})
    lt_curve = []
    for L in sorted({1, 2, 3, 5, 7, 10, 14, 21, 28, 35, 42, int(inp.lead_time_days)}):
        r = analytic(mu, sd, LabInput(**{**asdict(inp), "lead_time_days": float(L)}))
        lt_curve.append({"lead_time_days": L, "safety_stock": r["safety_stock"],
                         "reorder_point": r["reorder_point"],
                         "total_cost": r["annual_cost"]["total_excl_purchase"]})
    base_cost = base["annual_cost"]["total_excl_purchase"]
    tornado = []
    params = {"ordering_cost": "Ordering cost S", "holding_cost_annual": "Holding cost H",
              "shortage_cost": "Shortage cost p", "lead_time_days": "Lead time L",
              "mean": "Mean demand", "std": "Demand σ"}
    for key, label in params.items():
        vals = []
        for f in (0.75, 1.25):
            m2, s2, inp2 = mu, sd, LabInput(**asdict(inp))
            if key == "mean":
                m2 = mu * f
            elif key == "std":
                s2 = sd * f
            else:
                setattr(inp2, key, getattr(inp, key) * f)
            vals.append(analytic(m2, s2, inp2)["annual_cost"]["total_excl_purchase"])
        tornado.append({"parameter": label, "low": vals[0] - base_cost, "high": vals[1] - base_cost,
                        "low_value": vals[0], "high_value": vals[1]})
    tornado.sort(key=lambda r: -max(abs(r["low"]), abs(r["high"])))
    return {"cost_vs_q": q_curve, "service_level": sl_curve, "lead_time": lt_curve,
            "tornado": tornado, "tornado_base_cost": base_cost}


def synthetic_demand(mu: float, sd: float, days: int, seed: int) -> np.ndarray:
    """Negative-binomial (gamma–Poisson) demand matching mean and std when
    var > mean, otherwise Poisson."""
    rng = np.random.default_rng(seed)
    var = sd ** 2
    if mu <= 0:
        return np.zeros(days)
    if var <= mu:
        return rng.poisson(mu, days).astype(float)
    shape = mu ** 2 / (var - mu)
    lam = rng.gamma(shape, mu / shape, days)
    return rng.poisson(lam).astype(float)


def run_lab(inp: LabInput, history: tuple[list[date], np.ndarray] | None = None) -> dict:
    source = "parameters"
    dates = None
    if history is not None:
        dates, y = history
        y = np.asarray(y, float) * inp.demand_multiplier
        if len(y) < 120:
            raise ValueError("Product needs ≥ 120 days of history for the lab simulation.")
        mu = inp.mean_daily * inp.demand_multiplier if inp.mean_daily is not None else float(y.mean())
        sd = inp.std_daily * inp.demand_multiplier if inp.std_daily is not None else float(y.std(ddof=1))
        source = "product_history"
    else:
        mu = (inp.mean_daily or 0.0) * inp.demand_multiplier
        sd = (inp.std_daily if inp.std_daily is not None else np.sqrt(mu)) * inp.demand_multiplier
        y = synthetic_demand(mu, sd, 730, seed=2027)
        dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(730)]
    base = analytic(mu, sd, inp)
    out = {"inputs": asdict(inp), "demand": {"mean_daily": mu, "std_daily": sd, "source": source},
           "analytic": base, "sensitivity": _curves(mu, sd, inp, base)}
    if inp.simulate:
        split = max(90, len(y) // 2)
        train, test = y[:split], y[split:]
        cfg = SimConfig(lead_time_days=max(1, int(round(inp.lead_time_days))),
                        lead_time_std_days=inp.lead_time_std_days,
                        service_level=inp.service_level, ordering_cost=inp.ordering_cost,
                        holding_cost_annual=inp.holding_cost_annual,
                        shortage_cost=inp.shortage_cost, unit_cost=inp.unit_cost,
                        forecaster=inp.forecaster, seed=42,
                        safety_stock_method=inp.safety_stock_method)
        d0 = dates[0]
        comp = compare_policies(train, test, cfg, start_dow=d0.weekday(),
                                start_doy=d0.timetuple().tm_yday - 1)
        test_dates = [(dates[split] + timedelta(days=i)).isoformat() for i in range(len(test))]
        out["simulation"] = {
            "demand_source": (f"product history ×{inp.demand_multiplier:.2f}"
                              if source == "product_history"
                              else "SYNTHETIC negative-binomial demand (seed 2027)"),
            "train_days": len(train), "test_days": len(test),
            "test_start": test_dates[0] if test_dates else None,
            "policies": [{"policy": r.policy, "label": r.label, "metrics": r.metrics,
                          "params": r.params,
                          "trajectory": [{**t, "date": test_dates[t["day"]]} for t in r.trajectory]}
                         for r in comp["results"]],
        }
        best = min(comp["results"], key=lambda r: r.metrics["total_cost"])
        out["recommended_policy"] = {"policy": best.policy, "label": best.label,
                                     "reason": "lowest simulated total cost (ordering + holding + "
                                               "shortage) on the evaluation period",
                                     "fill_rate": best.metrics["fill_rate"]}
    return out
