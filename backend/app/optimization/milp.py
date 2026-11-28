"""Constrained multi-product replenishment planning (mixed-integer LP).

For one planning decision ("what do we order today?") across products i:

Decision variables
  n_i ∈ ℤ≥0   number of supplier packs ordered      (q_i = pack_i · n_i)
  y_i ∈ {0,1} 1 if product i is ordered
  u_i ≥ 0     coverage gap: units by which IP_i + q_i stays below ROP_i
  c_i ≥ 0     annualised cycle cost of running lot size q_i

Parameters
  IP_i inventory position, ROP_i reorder point, EOQ_i economic order quantity,
  D_i annual demand, S_i ordering cost, H_i annual holding cost per unit,
  c_i unit cost, v_i unit volume, p_i shortage penalty per unit,
  U_i = max(ROP_i + EOQ_i − IP_i, MOQ_i) rounded up to the pack (the
  unconstrained order-up-to quantity), B budget, C free storage capacity.

Objective
  min Σ_i  c_i + p_i · (D_i / EOQ_i) · u_i

  c_i is the convex cycle cost f(Q) = S·D/Q + H·Q/2 written as an epigraph
  of K tangent lines: c_i ≥ a_k y_i + b_k q_i with a_k = 2SD/Q_k and
  b_k = H/2 − SD/Q_k² at Q_k ∈ EOQ·{0.1,…,3}. Setting y_i = 0 makes c_i ≥ 0.
  The coverage gap is charged once per replenishment cycle at the EOQ rate
  (D/EOQ cycles per year) — an approximation that keeps the model linear.

Constraints
  u_i ≥ ROP_i − IP_i − q_i            coverage gap definition
  q_i ≤ U_i · y_i                     no ordering beyond the target position
  q_i ≥ MOQ_i · y_i                   minimum order quantity
  Σ c_i q_i ≤ B                       purchasing budget
  Σ v_i q_i ≤ C                       storage capacity

Without budget/storage limits a product below its ROP is ordered up to the
target (or to the cost-minimising lot if that is smaller); products above ROP
are not ordered because ordering only adds cost. When limits bind, the
solver trades the annual cost of smaller lots against the penalty on
uncovered reorder-point stock across all products jointly.

Solved with scipy.optimize.milp (HiGHS). If the solver fails or the problem
exceeds MAX_PRODUCTS, a greedy ratio heuristic is used and flagged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

MAX_PRODUCTS = 2000


@dataclass
class ProductInput:
    product_id: str
    inventory_position: float
    reorder_point: float
    eoq: float
    daily_demand: float
    ordering_cost: float
    holding_cost_annual: float
    unit_cost: float
    shortage_cost: float
    moq: float = 0.0
    pack_size: int = 1
    unit_volume: float = 0.0


@dataclass
class ProductPlan:
    product_id: str
    quantity: float
    unconstrained_quantity: float
    shortfall_vs_rop: float
    cost_estimate: dict
    explanation: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _unconstrained(p: ProductInput) -> float:
    if p.inventory_position > p.reorder_point:
        return 0.0
    target = p.reorder_point + p.eoq
    q = max(target - p.inventory_position, p.moq)
    pk = max(p.pack_size, 1)
    return math.ceil(q / pk) * pk


def solve(products: list[ProductInput], budget: float | None = None,
          capacity: float | None = None, time_limit: float = 10.0) -> dict:
    if not products:
        return {"status": "empty", "method": None, "plans": [], "totals": {}}
    if len(products) > MAX_PRODUCTS:
        return _greedy(products, budget, capacity, reason=f"> {MAX_PRODUCTS} products")
    n = len(products)
    pk = np.array([max(p.pack_size, 1) for p in products], float)
    unc = np.array([_unconstrained(p) for p in products])
    # upper bound on packs: target quantity (or one MOQ/pack) — never above unconstrained need
    ub_q = np.array([max(u, 0.0) for u in unc])
    ub_n = np.floor(ub_q / pk + 1e-9)
    hold_days = np.array([(p.eoq / (2 * p.daily_demand)) if p.daily_demand > 0 else 30.0
                          for p in products])
    S = np.array([p.ordering_cost for p in products])
    pen = np.array([p.shortage_cost for p in products])
    c = np.array([p.unit_cost for p in products])
    v = np.array([p.unit_volume for p in products])
    rop = np.array([p.reorder_point for p in products])
    ip = np.array([p.inventory_position for p in products])
    moq = np.array([p.moq for p in products])

    D = np.array([p.daily_demand * 365.0 for p in products])
    H = np.array([p.holding_cost_annual for p in products])
    eoq = np.array([max(p.eoq, 1e-6) for p in products])
    gap_w = pen * np.where(eoq > 0, D / eoq, 1.0)
    K = (0.1, 0.2, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0, 3.0)
    # variable order: [n (n), y (n), u (n), c (n)]
    obj = np.concatenate([np.zeros(n), np.zeros(n), gap_w, np.ones(n)])
    A, lo, hi = [], [], []

    def add(rows, lower, upper) -> None:
        A.append(rows)
        lo.append(lower)
        hi.append(upper)

    eye = np.eye(n)
    Z = np.zeros((n, n))
    inf = np.full(n, np.inf)
    zero = np.zeros(n)
    add(np.hstack([eye * pk, Z, eye, Z]), rop - ip, inf)                     # u + pk·n ≥ ROP − IP
    add(np.hstack([eye * pk, -eye * np.maximum(ub_q, 0), Z, Z]), -inf, zero)  # pk·n − U·y ≤ 0
    add(np.hstack([eye * pk, -eye * moq, Z, Z]), zero, inf)                  # pk·n − MOQ·y ≥ 0
    for k in K:                                                               # c − b_k·q − a_k·y ≥ 0
        Qk = np.maximum(eoq * k, 1e-6)
        a_k = 2 * S * D / Qk
        b_k = H / 2 - S * D / Qk ** 2
        add(np.hstack([-eye * (b_k * pk), -eye * a_k, Z, eye]), zero, inf)
    if budget is not None:
        add(np.concatenate([c * pk, zero, zero, zero])[None, :], [-np.inf], [budget])
    if capacity is not None:
        add(np.concatenate([v * pk, zero, zero, zero])[None, :], [-np.inf], [capacity])
    cons = LinearConstraint(np.vstack(A), np.concatenate(lo), np.concatenate(hi))
    bounds = Bounds(np.zeros(4 * n), np.concatenate([ub_n, np.ones(n), inf, inf]))
    integrality = np.concatenate([np.ones(n), np.ones(n), np.zeros(n), np.zeros(n)])
    res = milp(obj, constraints=cons, bounds=bounds, integrality=integrality,
               options={"time_limit": time_limit, "disp": False})
    if res.x is None:
        return _greedy(products, budget, capacity, reason=f"solver status: {res.message}")
    nn = np.rint(res.x[:n])
    q = nn * pk
    u = np.maximum(rop - ip - q, 0.0)
    return _package(products, q, unc, u, hold_days, budget, capacity,
                    method="MILP (scipy.optimize.milp / HiGHS)",
                    status="optimal" if res.status == 0 else str(res.message),
                    objective=float(res.fun))


def _greedy(products, budget, capacity, reason: str) -> dict:
    """Allocate packs in order of shortage penalty per unit of the scarcest resource."""
    unc = np.array([_unconstrained(p) for p in products])
    q = np.zeros(len(products))
    b_left = budget if budget is not None else math.inf
    c_left = capacity if capacity is not None else math.inf
    order = sorted(range(len(products)), key=lambda i: -products[i].shortage_cost /
                   max(products[i].unit_cost + products[i].unit_volume, 1e-9))
    for i in order:
        p = products[i]
        need = unc[i]
        if need <= 0:
            continue
        pk = max(p.pack_size, 1)
        afford = need
        if p.unit_cost > 0 and math.isfinite(b_left):
            afford = min(afford, math.floor(b_left / p.unit_cost / pk) * pk)
        if p.unit_volume > 0 and math.isfinite(c_left):
            afford = min(afford, math.floor(c_left / p.unit_volume / pk) * pk)
        if afford < p.moq or afford <= 0:
            continue
        q[i] = afford
        b_left -= afford * p.unit_cost
        c_left -= afford * p.unit_volume
    rop = np.array([p.reorder_point for p in products])
    ip = np.array([p.inventory_position for p in products])
    hold_days = np.array([(p.eoq / (2 * p.daily_demand)) if p.daily_demand > 0 else 30.0
                          for p in products])
    out = _package(products, q, unc, np.maximum(rop - ip - q, 0), hold_days, budget, capacity,
                   method="Greedy heuristic (penalty per resource unit)", status="heuristic",
                   objective=None)
    out["heuristic_reason"] = reason
    out["limitations"] = "Greedy allocation is not guaranteed optimal."
    return out


def _package(products, q, unc, u, hold_days, budget, capacity, method, status, objective):
    plans = []
    spend = float(sum(qq * p.unit_cost for qq, p in zip(q, products)))
    vol = float(sum(qq * p.unit_volume for qq, p in zip(q, products)))
    # A limit is binding if some under-supplied product cannot fit one more pack.
    short = [(p, max(p.pack_size, 1)) for p, qq, un in zip(products, q, unc) if qq < un - 1e-9]
    budget_binding = budget is not None and any(
        budget - spend < pk * p.unit_cost - 1e-9 for p, pk in short if p.unit_cost > 0)
    cap_binding = capacity is not None and any(
        capacity - vol < pk * p.unit_volume - 1e-12 for p, pk in short if p.unit_volume > 0)
    for p, qq, uu, un, hd in zip(products, q, u, unc, hold_days):
        expl, warn = [], []
        if un == 0:
            expl.append(f"Inventory position {p.inventory_position:,.0f} > reorder point "
                        f"{p.reorder_point:,.0f}: no order needed.")
        elif qq >= un - 1e-9:
            expl.append(f"Below reorder point; ordering up to target ROP+EOQ = "
                        f"{p.reorder_point + p.eoq:,.0f} (rounded to MOQ/pack) → {qq:,.0f} units.")
        else:
            expl.append(f"Needed {un:,.0f} units but constraints allowed {qq:,.0f}.")
            if budget_binding:
                warn.append("Purchasing budget is binding.")
            if cap_binding:
                warn.append("Storage capacity is binding.")
            if qq == 0 and p.moq > 0:
                warn.append(f"MOQ {p.moq:,.0f} could not be met within remaining resources.")
        if uu > 0:
            warn.append(f"Position after ordering stays {uu:,.0f} units below the reorder point: "
                        "elevated stockout risk.")
        plans.append(ProductPlan(
            p.product_id, float(qq), float(un), float(uu),
            {"ordering": p.ordering_cost if qq > 0 else 0.0,
             "holding_estimate": qq * p.holding_cost_annual / 365 * hd,
             "shortage_exposure": uu * p.shortage_cost,
             "purchase": qq * p.unit_cost},
            expl, warn).__dict__)
    return {"status": status, "method": method, "objective": objective, "plans": plans,
            "totals": {"spend": spend, "volume": vol, "budget": budget, "capacity": capacity,
                       "budget_binding": bool(budget_binding),
                       "capacity_binding": bool(cap_binding),
                       "products_ordered": int(sum(1 for x in q if x > 0))}}
