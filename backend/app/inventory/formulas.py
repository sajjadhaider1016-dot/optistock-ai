"""Core inventory mathematics.

Every function here is pure (no I/O, no database) so it can be unit-tested
against textbook examples. See docs/MATHEMATICAL_MODEL.md for derivations,
assumptions and references.

Conventions
-----------
* Demand quantities are in *units*; time is in *days* unless the name says
  ``annual``.
* Holding cost ``H`` is per unit per year; ``h_daily = H / 365``.
* Functions never raise on economically degenerate-but-valid inputs (zero
  demand, zero ordering cost). They raise ``InventoryInputError`` on inputs
  that are invalid (negative quantities, service level outside (0, 1)).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import norm

DAYS_PER_YEAR = 365.0


class InventoryInputError(ValueError):
    """Raised for parameter values that make a formula meaningless."""


@dataclass
class Result:
    value: float
    warnings: list[str] = field(default_factory=list)


def _require_non_negative(**kwargs: float) -> None:
    for name, v in kwargs.items():
        if v is None or not math.isfinite(v):
            raise InventoryInputError(f"{name} must be a finite number (got {v!r})")
        if v < 0:
            raise InventoryInputError(f"{name} must be >= 0 (got {v})")


# ---------------------------------------------------------------------------
# Economic Order Quantity
# ---------------------------------------------------------------------------

def eoq(annual_demand: float, ordering_cost: float, holding_cost_annual: float) -> Result:
    """Classic Harris–Wilson EOQ = sqrt(2 D S / H).

    Assumptions: constant, known demand rate; instantaneous replenishment;
    no quantity discounts; no shortages. Used here as the *cycle stock*
    component of a stochastic (s, Q) policy, which is a standard
    approximation (Silver, Pyke & Thomas, 2017, ch. 6).
    """
    _require_non_negative(annual_demand=annual_demand, ordering_cost=ordering_cost,
                          holding_cost_annual=holding_cost_annual)
    warnings: list[str] = []
    if annual_demand == 0:
        return Result(0.0, ["Annual demand is zero: no replenishment is required."])
    if holding_cost_annual == 0:
        raise InventoryInputError(
            "Holding cost is zero: EOQ is unbounded. Provide a positive holding cost "
            "(e.g. capital cost rate x unit cost)."
        )
    if ordering_cost == 0:
        warnings.append("Ordering cost is zero: EOQ collapses to 0; order quantity will be "
                        "governed by MOQ / pack-size / lot-for-lot logic.")
    return Result(math.sqrt(2.0 * annual_demand * ordering_cost / holding_cost_annual), warnings)


# ---------------------------------------------------------------------------
# Service level & safety stock
# ---------------------------------------------------------------------------

def z_value(cycle_service_level: float) -> float:
    """Standard normal quantile for a cycle service level (probability of no
    stockout during a replenishment cycle)."""
    if not (0.0 < cycle_service_level < 1.0):
        raise InventoryInputError("Service level must be strictly between 0 and 1.")
    return float(norm.ppf(cycle_service_level))


def safety_stock(z: float, sigma_daily: float, lead_time_days: float,
                 lead_time_std_days: float = 0.0, mean_daily: float = 0.0) -> Result:
    """Safety stock.

    Constant lead time:   SS = z * sigma_d * sqrt(L)
    Variable lead time:   SS = z * sqrt(L * sigma_d^2 + d^2 * sigma_L^2)

    The variable-lead-time form assumes daily demands are i.i.d. and
    independent of the lead time (Silver, Pyke & Thomas 2017, eq. 6.7).
    """
    _require_non_negative(sigma_daily=sigma_daily, lead_time_days=lead_time_days,
                          lead_time_std_days=lead_time_std_days, mean_daily=mean_daily)
    warnings: list[str] = []
    if lead_time_std_days > 0:
        sigma_ltd = math.sqrt(lead_time_days * sigma_daily ** 2 + mean_daily ** 2 * lead_time_std_days ** 2)
    else:
        sigma_ltd = sigma_daily * math.sqrt(lead_time_days)
    if z < 0:
        warnings.append("Service level below 50% gives negative safety stock.")
    return Result(z * sigma_ltd, warnings)


def lead_time_demand_sigma(sigma_daily: float, lead_time_days: float,
                           lead_time_std_days: float = 0.0, mean_daily: float = 0.0) -> float:
    if lead_time_std_days > 0:
        return math.sqrt(lead_time_days * sigma_daily ** 2 + mean_daily ** 2 * lead_time_std_days ** 2)
    return sigma_daily * math.sqrt(lead_time_days)


def normality_warnings(mean_daily: float, sigma_daily: float, lead_time_days: float,
                       zero_share: float | None = None) -> list[str]:
    """Warnings when the normal approximation of lead-time demand is doubtful."""
    out: list[str] = []
    if mean_daily <= 0:
        return ["No positive demand observed: normal safety-stock formula is not meaningful."]
    ltd_mean = mean_daily * lead_time_days
    ltd_sigma = sigma_daily * math.sqrt(max(lead_time_days, 0))
    if ltd_sigma > 0 and ltd_mean / ltd_sigma < 2.0:
        out.append("Lead-time demand coefficient of variation is high (mean/σ < 2): the normal "
                   "approximation puts noticeable probability on negative demand; safety stock "
                   "may be mis-estimated.")
    if zero_share is not None and zero_share > 0.5:
        out.append(f"{zero_share:.0%} of days have zero demand (intermittent). Normal-based "
                   "safety stock assumptions are weak; consider Croston/SBA forecasts and "
                   "simulation-based service evaluation.")
    return out


def reorder_point(expected_lead_time_demand: float, safety_stock_units: float) -> float:
    """ROP = E[demand during lead time] + SS."""
    _require_non_negative(expected_lead_time_demand=expected_lead_time_demand)
    return expected_lead_time_demand + safety_stock_units


def inventory_position(on_hand: float, on_order: float, backorders: float = 0.0) -> float:
    """IP = on-hand + on-order - backorders."""
    _require_non_negative(on_order=on_order, backorders=backorders)
    return on_hand + on_order - backorders


# ---------------------------------------------------------------------------
# Normal loss function, fill rate, expected cost
# ---------------------------------------------------------------------------

def standard_normal_loss(z: float) -> float:
    """G(z) = φ(z) - z (1 - Φ(z)): expected units short per unit σ."""
    return float(norm.pdf(z) - z * (1.0 - norm.cdf(z)))


def expected_fill_rate(order_qty: float, sigma_ltd: float, z: float) -> float:
    """Fill rate (fraction of demand met from stock) for an (s, Q) policy with
    normal lead-time demand: β = 1 - σ_L G(z) / Q. Distinct from the cycle
    service level Φ(z)."""
    if order_qty <= 0:
        return 0.0
    return max(0.0, 1.0 - sigma_ltd * standard_normal_loss(z) / order_qty)


@dataclass
class AnnualCost:
    ordering: float
    holding: float
    shortage: float
    purchase: float

    @property
    def total_excl_purchase(self) -> float:
        return self.ordering + self.holding + self.shortage

    @property
    def total(self) -> float:
        return self.total_excl_purchase + self.purchase

    def as_dict(self) -> dict[str, float]:
        return {"ordering": self.ordering, "holding": self.holding, "shortage": self.shortage,
                "purchase": self.purchase, "total_excl_purchase": self.total_excl_purchase,
                "total": self.total}


def expected_annual_cost(annual_demand: float, order_qty: float, ordering_cost: float,
                         holding_cost_annual: float, safety_stock_units: float,
                         sigma_ltd: float, z: float, shortage_cost_per_unit: float,
                         unit_cost: float = 0.0) -> AnnualCost:
    """Analytic expected annual cost of an (s, Q) policy (backorder approximation):

        ordering = (D / Q) S
        holding  = H (Q / 2 + SS)
        shortage = p (D / Q) σ_L G(z)
        purchase = c D           (reported separately; identical across Q)
    """
    _require_non_negative(annual_demand=annual_demand, order_qty=order_qty,
                          ordering_cost=ordering_cost, holding_cost_annual=holding_cost_annual,
                          shortage_cost_per_unit=shortage_cost_per_unit, unit_cost=unit_cost)
    if order_qty == 0 or annual_demand == 0:
        return AnnualCost(0.0, holding_cost_annual * max(safety_stock_units, 0), 0.0, 0.0)
    cycles = annual_demand / order_qty
    return AnnualCost(
        ordering=cycles * ordering_cost,
        holding=holding_cost_annual * (order_qty / 2.0 + max(safety_stock_units, 0.0)),
        shortage=shortage_cost_per_unit * cycles * sigma_ltd * standard_normal_loss(z),
        purchase=unit_cost * annual_demand,
    )


# ---------------------------------------------------------------------------
# Order quantity with practical constraints
# ---------------------------------------------------------------------------

@dataclass
class OrderDecision:
    quantity: float
    reorder_triggered: bool
    unconstrained_quantity: float
    explanation: list[str]
    warnings: list[str]
    binding_constraints: list[str]


def round_to_pack(qty: float, pack_size: int, up: bool = True) -> float:
    if pack_size <= 1:
        return float(math.ceil(qty) if up else math.floor(qty))
    packs = math.ceil(qty / pack_size) if up else math.floor(qty / pack_size)
    return float(packs * pack_size)


def recommend_order(inv_position: float, reorder_pt: float, base_qty: float,
                    moq: float = 0.0, pack_size: int = 1, unit_cost: float = 0.0,
                    budget: float | None = None, unit_volume: float = 0.0,
                    free_capacity: float | None = None) -> OrderDecision:
    """(s, nQ) ordering rule with MOQ, pack size, budget and capacity.

    If IP <= s, order the smallest multiple n*Q that lifts IP above s, then
    round up to MOQ and pack size; finally cap by budget and free capacity
    (rounding *down* to a pack). Each adjustment is recorded.
    """
    _require_non_negative(moq=moq, unit_cost=unit_cost, unit_volume=unit_volume)
    expl: list[str] = []
    warns: list[str] = []
    binding: list[str] = []
    if inv_position > reorder_pt:
        expl.append(f"Inventory position {inv_position:,.1f} is above the reorder point "
                    f"{reorder_pt:,.1f}: no order needed now.")
        return OrderDecision(0.0, False, 0.0, expl, warns, binding)

    q_base = max(base_qty, 1.0)
    n = max(1, math.floor((reorder_pt - inv_position) / q_base) + 1)
    q = n * q_base
    expl.append(f"Inventory position {inv_position:,.1f} ≤ reorder point {reorder_pt:,.1f}: "
                f"order {n} × base lot {q_base:,.1f} = {q:,.1f} units so position exceeds the ROP.")
    unconstrained = q
    if q < moq:
        q = moq
        binding.append("minimum_order_quantity")
        expl.append(f"Raised to supplier MOQ of {moq:,.0f}.")
    q_rounded = round_to_pack(q, pack_size, up=True)
    if q_rounded != q:
        expl.append(f"Rounded up to pack size {pack_size} → {q_rounded:,.0f}.")
        if pack_size > 1:
            binding.append("pack_size")
    q = q_rounded

    if budget is not None and unit_cost > 0 and q * unit_cost > budget:
        cap = round_to_pack(budget / unit_cost, pack_size, up=False)
        binding.append("budget")
        warns.append(f"Budget {budget:,.2f} allows only {cap:,.0f} units (needed {q:,.0f}).")
        q = cap
    if free_capacity is not None and unit_volume > 0 and q * unit_volume > free_capacity:
        cap = round_to_pack(free_capacity / unit_volume, pack_size, up=False)
        binding.append("storage_capacity")
        warns.append(f"Storage capacity allows only {cap:,.0f} units (needed {q:,.0f}).")
        q = min(q, cap)
    if 0 < q < moq:
        warns.append(f"Constrained quantity {q:,.0f} is below MOQ {moq:,.0f}; supplier may refuse. "
                     "Order suppressed.")
        q = 0.0
    if q <= 0 and unconstrained > 0:
        warns.append("Reorder needed but constraints prevent any order: stockout risk is elevated.")
    return OrderDecision(float(q), True, float(unconstrained), expl, warns, binding)


# ---------------------------------------------------------------------------
# Distribution-free (empirical) protection level
# ---------------------------------------------------------------------------

SAFETY_STOCK_METHODS = ("normal", "empirical")


def empirical_lead_time_quantile(series, lead_time_days: float, lead_time_std_days: float,
                                 service_level: float, n_samples: int = 4000,
                                 seed: int = 0, undershoot_demand=None) -> Result | None:
    """α-quantile of the sum of ``series`` over a (possibly random) lead time,
    estimated with a moving-block bootstrap.

    Each sample draws a lead time L_i = max(1, round(N(L, σ_L))) and a random
    start day, then sums ``series`` over L_i *consecutive* days. Consecutive
    blocks keep weekday closures, autocorrelation and lumpy wholesale orders
    that the normal approximation smooths away. ``series`` is either demand
    minus its mean (traditional policies) or daily forecast errors
    (forecast-driven policy), so the quantile is the safety stock directly.

    Undershoot: with periodic (daily) review the inventory position is already
    below the reorder point by U when an order is triggered. If
    ``undershoot_demand`` (daily demand history) is given, each sample adds
    U = V·W with V drawn proportionally to its size (size-biased daily demand)
    and W ~ Uniform(0, 1) — the stationary excess distribution of renewal
    theory, E[U] = E[D²] / (2E[D]).

    Returns None when history is shorter than twice the longest sampled lead time.
    """
    if not (0.0 < service_level < 1.0):
        raise InventoryInputError("Service level must be strictly between 0 and 1.")
    y = np.asarray(series, dtype=float)
    y = y[np.isfinite(y)]
    L = max(1, int(round(lead_time_days)))
    rng = np.random.default_rng(seed)
    if lead_time_std_days > 0:
        Ls = np.clip(np.rint(rng.normal(lead_time_days, lead_time_std_days, n_samples)), 1, None).astype(int)
    else:
        Ls = np.full(n_samples, L, dtype=int)
    if len(y) < 2 * int(Ls.max()):
        return None
    cs = np.concatenate([[0.0], np.cumsum(y)])
    starts = (rng.random(n_samples) * (len(y) - Ls + 1)).astype(int)
    sums = cs[starts + Ls] - cs[starts]
    if undershoot_demand is not None:
        d = np.asarray(undershoot_demand, dtype=float)
        d = d[np.isfinite(d) & (d > 0)]
        if len(d):
            v = rng.choice(d, size=n_samples, p=d / d.sum())
            sums = sums + v * rng.random(n_samples)
    warns = []
    n_windows = len(y) - L + 1
    if n_windows < 60:
        warns.append(f"Empirical safety stock uses only {n_windows} overlapping lead-time windows; "
                     "the quantile is uncertain.")
    return Result(float(np.quantile(sums, service_level)), warns)


def protection_stock(method: str, service_level: float, lead_time_days: float,
                     lead_time_std_days: float, sigma: float, mean_rate: float,
                     deviations=None, demand=None, seed: int = 0) -> tuple[float, str, list[str]]:
    """Safety stock by the chosen method; returns (units, method actually used, warnings).

    normal:    z·√(Lσ² + μ²σ_L²)
    empirical: bootstrap α-quantile of lead-time sums of ``deviations`` (demand
               minus its mean, or forecast errors) plus daily-review undershoot
               drawn from ``demand``; lead-time variability enters through the
               sampled block lengths. Falls back to normal when history is short.
    """
    if method not in SAFETY_STOCK_METHODS:
        raise InventoryInputError(f"safety_stock_method must be one of {SAFETY_STOCK_METHODS}")
    z = z_value(service_level)
    if method == "empirical" and deviations is not None:
        dev = np.asarray(deviations, dtype=float)
        shift = mean_rate if lead_time_std_days > 0 else 0.0
        r = empirical_lead_time_quantile(dev + shift, lead_time_days, lead_time_std_days, service_level,
                                         seed=seed, undershoot_demand=demand)
        if r is not None:
            return max(r.value - shift * lead_time_days, 0.0), "empirical", r.warnings
        normal = safety_stock(z, sigma, lead_time_days, lead_time_std_days, mean_rate)
        return normal.value, "normal", ["Too little history for the empirical method; used the normal formula."]
    normal = safety_stock(z, sigma, lead_time_days, lead_time_std_days, mean_rate)
    return normal.value, "normal", normal.warnings
