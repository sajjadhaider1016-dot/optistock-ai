"""Discrete-time (daily) inventory simulator.

Day t sequence of events (identical for every policy):
  1. Receive purchase orders whose arrival day is t.
  2. (backorder mode) Serve outstanding backorders from on-hand stock.
  3. Observe demand d_t; serve min(on_hand, d_t); the rest is lost or backordered.
  4. Accrue holding cost on end-of-day on-hand stock: (H/365)·on_hand.
  5. Review: compute inventory position IP = on_hand + on_order - backorders and
     ask the policy for an order quantity; an order placed on day t arrives on
     day t + L_t, where L_t comes from a lead-time sequence that is sampled
     *once* per experiment and shared by all policies (common random numbers).

Fairness guarantees (tested in tests/test_simulation.py):
  * identical demand sequence, initial inventory, lead-time draws and cost
    parameters for every policy;
  * policies may only read demand strictly before the current day for
    parameter estimation (the dynamic policy refits on history[: train + t]).

Assumptions (documented in docs/MATHEMATICAL_MODEL.md):
  * historical sales are treated as true demand (UCI data records sales, not
    demand; censoring by historical stockouts is not observable);
  * no capacity limit on a single order; MOQ and pack size are applied;
  * purchase cost is reported separately and excluded from the comparison
    total, because the shortage penalty already represents lost margin.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np

from ..forecasting.models import make_model
from ..inventory import formulas as F


@dataclass
class SimConfig:
    lead_time_days: int = 7
    lead_time_std_days: float = 0.0
    service_level: float = 0.95
    ordering_cost: float = 50.0
    holding_cost_annual: float = 2.0
    shortage_cost: float = 5.0
    unit_cost: float = 0.0
    moq: float = 0.0
    pack_size: int = 1
    unmet_mode: str = "lost_sales"          # or "backorder"
    baseline_review_days: int = 14
    dynamic_refit_every: int = 7
    dynamic_window_days: int = 365
    forecaster: str = "ses"
    seed: int = 42
    initial_inventory: float | None = None
    safety_stock_method: str = "empirical"  # "normal" (z·σ·√L) or "empirical" (bootstrap quantile)

    def validate(self) -> None:
        if self.lead_time_days < 1 or self.lead_time_days > 180:
            raise ValueError("lead_time_days must be in [1, 180].")
        if self.lead_time_std_days < 0:
            raise ValueError("lead_time_std_days must be >= 0.")
        F.z_value(self.service_level)
        for k in ("ordering_cost", "holding_cost_annual", "shortage_cost", "unit_cost", "moq"):
            if getattr(self, k) < 0:
                raise ValueError(f"{k} must be >= 0.")
        if self.holding_cost_annual == 0:
            raise ValueError("holding_cost_annual must be > 0.")
        if self.unmet_mode not in ("lost_sales", "backorder"):
            raise ValueError("unmet_mode must be 'lost_sales' or 'backorder'.")
        if self.pack_size < 1:
            raise ValueError("pack_size must be >= 1.")
        if self.safety_stock_method not in F.SAFETY_STOCK_METHODS:
            raise ValueError(f"safety_stock_method must be one of {F.SAFETY_STOCK_METHODS}.")


def protection(cfg: SimConfig, deviations: np.ndarray, sigma: float, mean_rate: float,
               z: float, demand: np.ndarray | None = None) -> tuple[float, str]:
    """Safety stock via ``formulas.protection_stock`` (shared with the planner)."""
    ss, used, _ = F.protection_stock(cfg.safety_stock_method, cfg.service_level, cfg.lead_time_days,
                                     cfg.lead_time_std_days, sigma, mean_rate, deviations, demand,
                                     seed=cfg.seed)
    return ss, used


def sample_lead_times(n_days: int, cfg: SimConfig) -> np.ndarray:
    rng = np.random.default_rng(cfg.seed)
    if cfg.lead_time_std_days <= 0:
        return np.full(n_days, cfg.lead_time_days, dtype=int)
    draws = rng.normal(cfg.lead_time_days, cfg.lead_time_std_days, n_days)
    return np.clip(np.rint(draws), 1, None).astype(int)


def _apply_lot_rules(q: float, cfg: SimConfig) -> float:
    if q <= 0:
        return 0.0
    q = max(q, cfg.moq)
    return F.round_to_pack(q, cfg.pack_size, up=True)


# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------

class Policy:
    key = "base"
    label = "Base"

    def prepare(self, train: np.ndarray, cfg: SimConfig, start_dow: int, start_doy: int) -> None:
        self.cfg = cfg
        self.train = train
        self.start_dow, self.start_doy = start_dow, start_doy

    def decide(self, t: int, ip: float, demand_so_far: np.ndarray) -> tuple[float, float | None]:
        """Return (order quantity, current reorder point or None)."""
        raise NotImplementedError

    def params(self) -> dict:
        return {}


class BaselinePolicy(Policy):
    key, label = "baseline", "Baseline: replenish last period's sales"

    def prepare(self, train, cfg, start_dow, start_doy):
        super().prepare(train, cfg, start_dow, start_doy)
        self.R = cfg.baseline_review_days

    def decide(self, t, ip, demand_so_far):
        if t % self.R != 0 or t == 0:
            return 0.0, None
        q = float(np.sum(demand_so_far[-self.R:]))
        return _apply_lot_rules(q, self.cfg), None

    def params(self):
        return {"review_period_days": self.R,
                "rule": "every R days order the units sold in the previous R days"}


class TraditionalPolicy(Policy):
    key, label = "traditional", "Traditional EOQ + reorder point (static)"

    def prepare(self, train, cfg, start_dow, start_doy):
        super().prepare(train, cfg, start_dow, start_doy)
        mu = float(np.mean(train)) if len(train) else 0.0
        sd = float(np.std(train, ddof=1)) if len(train) > 1 else 0.0
        z = F.z_value(cfg.service_level)
        L = cfg.lead_time_days
        self.mu, self.sd = mu, sd
        self.ss, self.ss_method = protection(cfg, train - mu, sd, mu, z, train)
        self.s = F.reorder_point(mu * L, self.ss)
        self.Q = F.eoq(mu * F.DAYS_PER_YEAR, cfg.ordering_cost, cfg.holding_cost_annual).value

    def decide(self, t, ip, demand_so_far):
        if ip > self.s or self.Q <= 0:
            return 0.0, self.s
        n = math.floor((self.s - ip) / self.Q) + 1
        return _apply_lot_rules(n * self.Q, self.cfg), self.s

    def params(self):
        return {"mean_daily_demand": self.mu, "std_daily_demand": self.sd,
                "safety_stock": self.ss, "safety_stock_method": self.ss_method,
                "reorder_point": self.s, "order_quantity": self.Q,
                "estimation": "training window mean and std; fixed for the whole test period"}


class RollingTraditionalPolicy(Policy):
    """Ablation: the traditional formulas, but μ and σ are re-estimated from a
    trailing window every refit period. Separates the value of *re-estimating*
    parameters from the value of the *forecast model* itself."""

    key, label = "rolling_traditional", "Ablation: EOQ + ROP re-estimated (rolling 90 d)"
    window = 90

    def prepare(self, train, cfg, start_dow, start_doy):
        super().prepare(train, cfg, start_dow, start_doy)
        self.z = F.z_value(cfg.service_level)
        self.updates = 0
        self._estimate(train)

    def _estimate(self, history: np.ndarray) -> None:
        w = history[-self.window:]
        mu = float(np.mean(w)) if len(w) else 0.0
        sd = float(np.std(w, ddof=1)) if len(w) > 1 else 0.0
        L = self.cfg.lead_time_days
        self.ss, self.ss_method = protection(self.cfg, w - mu, sd, mu, self.z, w)
        self.s = F.reorder_point(mu * L, self.ss)
        self.Q = F.eoq(mu * F.DAYS_PER_YEAR, self.cfg.ordering_cost, self.cfg.holding_cost_annual).value
        self.updates += 1

    def decide(self, t, ip, demand_so_far):
        if t > 0 and t % self.cfg.dynamic_refit_every == 0:
            self._estimate(np.concatenate([self.train, demand_so_far]))
        if ip > self.s or self.Q <= 0:
            return 0.0, self.s
        n = math.floor((self.s - ip) / self.Q) + 1
        return _apply_lot_rules(n * self.Q, self.cfg), self.s

    def params(self):
        return {"window_days": self.window, "refit_every_days": self.cfg.dynamic_refit_every,
                "parameter_updates": self.updates, "safety_stock_method": self.ss_method,
                "estimation": "trailing-window mean/std, same formulas as traditional"}


class ForecastDrivenPolicy(Policy):
    key, label = "forecast_driven", "Forecast-driven dynamic (s, Q)"

    def prepare(self, train, cfg, start_dow, start_doy):
        super().prepare(train, cfg, start_dow, start_doy)
        self.z = F.z_value(cfg.service_level)
        self.n_train = len(train)
        self.errors: list[float] = []
        self.pending_forecast: dict[int, float] = {}
        self.history_params: list[dict] = []
        # Initial residual scale from a quick 1-step in-sample check on the train tail
        self.sigma_e0 = self._initial_sigma(train)
        self._refit(train, 0)

    def _initial_sigma(self, y: np.ndarray) -> float:
        from ..forecasting.evaluation import rolling_origin_backtest
        try:
            bt = rolling_origin_backtest(y, self.cfg.forecaster, horizon=14, n_folds=4,
                                         start_dow=self.start_dow, start_doy=self.start_doy,
                                         min_train=60, seed=self.cfg.seed)
            res = [r for step in bt.residuals_by_step for r in step]
            # time-ordered backtest errors (fold by fold) seed the empirical method
            self.errors0 = [a - p for f in bt.folds for a, p in zip(f.actual, f.forecast)]
            return float(np.std(res, ddof=1)) if len(res) > 2 else float(np.std(y))
        except ValueError:
            self.errors0 = list(np.asarray(y, float) - (np.mean(y) if len(y) else 0.0))
            return float(np.std(y)) if len(y) > 1 else 0.0

    def _refit(self, history: np.ndarray, t: int) -> None:
        cfg = self.cfg
        window = history[-cfg.dynamic_window_days:]
        offset = len(history) - len(window)
        model = make_model(cfg.forecaster, seed=cfg.seed).fit(
            window, start_dow=(self.start_dow + offset) % 7,
            start_doy=(self.start_doy + offset) % 365)
        horizon = cfg.lead_time_days + cfg.dynamic_refit_every
        fc = np.maximum(model.predict(horizon), 0.0)
        for k in range(cfg.dynamic_refit_every):
            self.pending_forecast[t + k] = float(fc[k])
        sigma_e = (float(np.std(self.errors[-90:], ddof=1)) if len(self.errors) >= 14
                   else self.sigma_e0)
        L = cfg.lead_time_days
        ltd = float(np.sum(fc[:L]))
        mean_rate = float(np.mean(fc))
        errs = np.asarray(self.errors[-90:] if len(self.errors) >= 28 else self.errors0, float)
        ss, self.ss_method = protection(cfg, errs, sigma_e, mean_rate, self.z, history[-90:])
        self.s = F.reorder_point(ltd, ss)
        self.Q = F.eoq(mean_rate * F.DAYS_PER_YEAR, cfg.ordering_cost,
                       cfg.holding_cost_annual).value
        self.history_params.append({"day": t, "lead_time_demand": ltd, "sigma_e": sigma_e,
                                    "safety_stock": ss, "reorder_point": self.s,
                                    "order_quantity": self.Q})

    def observe(self, t: int, actual: float) -> None:
        if t in self.pending_forecast:
            self.errors.append(actual - self.pending_forecast.pop(t))

    def decide(self, t, ip, demand_so_far):
        if t > 0 and t % self.cfg.dynamic_refit_every == 0:
            self._refit(np.concatenate([self.train, demand_so_far]), t)
        if ip > self.s or self.Q <= 0:
            return 0.0, self.s
        n = math.floor((self.s - ip) / self.Q) + 1
        return _apply_lot_rules(n * self.Q, self.cfg), self.s

    def params(self):
        return {"forecaster": self.cfg.forecaster, "refit_every_days": self.cfg.dynamic_refit_every,
                "window_days": self.cfg.dynamic_window_days,
                "sigma_rule": "std of the last 90 realised daily forecast errors (initial: backtest)",
                "reorder_point_rule": ("Σ forecast over lead time + bootstrap α-quantile of lead-time "
                                       "forecast-error sums" if self.ss_method == "empirical"
                                       else "Σ forecast over lead time + z·σ_e·√L"),
                "safety_stock_method": self.ss_method,
                "parameter_updates": len(self.history_params)}


POLICIES = {p.key: p for p in (BaselinePolicy, TraditionalPolicy, RollingTraditionalPolicy,
                                ForecastDrivenPolicy)}


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

@dataclass
class SimResult:
    policy: str
    label: str
    metrics: dict
    params: dict
    trajectory: list[dict] = field(default_factory=list)


def default_initial_inventory(train: np.ndarray, cfg: SimConfig) -> float:
    """Policy-agnostic starting stock: mean daily demand × (L + 14 days)."""
    mu = float(np.mean(train)) if len(train) else 0.0
    return float(round(mu * (cfg.lead_time_days + 14)))


def simulate(train: np.ndarray, test: np.ndarray, policy_key: str, cfg: SimConfig,
             lead_times: np.ndarray | None = None, start_dow: int = 0, start_doy: int = 0,
             keep_trajectory: bool = True) -> SimResult:
    cfg.validate()
    train = np.asarray(train, float)
    test = np.asarray(test, float)
    n = len(test)
    if lead_times is None:
        lead_times = sample_lead_times(n, cfg)
    policy = POLICIES[policy_key]()
    policy.prepare(train, cfg, start_dow, start_doy)
    on_hand = cfg.initial_inventory if cfg.initial_inventory is not None else \
        default_initial_inventory(train, cfg)
    initial = on_hand
    backlog = 0.0
    pipeline: dict[int, float] = {}
    h_daily = cfg.holding_cost_annual / F.DAYS_PER_YEAR

    tot = dict(demand=0.0, fulfilled=0.0, unmet=0.0, orders=0, ordered_units=0.0,
               holding=0.0, ordering=0.0, shortage=0.0, purchase=0.0, inv_sum=0.0,
               stockout_days=0, stockout_events=0)
    cycles_total, cycles_with_stockout = 1, 0
    cycle_had_stockout = False
    prev_short = False
    traj: list[dict] = []

    for t in range(n):
        arrived = pipeline.pop(t, 0.0)
        if arrived > 0:
            # a replenishment arrival closes the current cycle
            if t > 0:
                cycles_with_stockout += int(cycle_had_stockout)
                cycles_total += 1
                cycle_had_stockout = False
            on_hand += arrived
            tot["purchase"] += arrived * cfg.unit_cost
        start_on_hand = on_hand
        if backlog > 0 and on_hand > 0:
            served = min(backlog, on_hand)
            backlog -= served
            on_hand -= served
        d = test[t]
        filled = min(on_hand, d)
        short = d - filled
        on_hand -= filled
        if cfg.unmet_mode == "backorder":
            backlog += short
        tot["demand"] += d
        tot["fulfilled"] += filled
        tot["unmet"] += short
        tot["shortage"] += short * cfg.shortage_cost
        if short > 1e-9:
            tot["stockout_days"] += 1
            cycle_had_stockout = True
            if not prev_short:
                tot["stockout_events"] += 1
        prev_short = short > 1e-9
        tot["holding"] += on_hand * h_daily
        tot["inv_sum"] += on_hand

        if isinstance(policy, ForecastDrivenPolicy):
            policy.observe(t, d)
        on_order = sum(pipeline.values())
        ip = F.inventory_position(on_hand, on_order, backlog)
        q, rop = policy.decide(t + 1, ip, test[: t + 1])  # decision for tomorrow, using data ≤ t
        if q > 0:
            arrival = t + 1 + int(lead_times[t])
            if arrival < n:
                pipeline[arrival] = pipeline.get(arrival, 0.0) + q
            tot["orders"] += 1
            tot["ordered_units"] += q
            tot["ordering"] += cfg.ordering_cost
        if keep_trajectory:
            traj.append({"day": t, "demand": d, "on_hand_start": start_on_hand,
                         "on_hand_end": on_hand, "fulfilled": filled, "unmet": short,
                         "backlog": backlog, "inventory_position": ip + q,
                         "reorder_point": rop, "order_qty": q, "arrived": arrived})
    cycles_with_stockout += int(cycle_had_stockout)
    total = tot["ordering"] + tot["holding"] + tot["shortage"]
    m = {
        "total_cost": total,
        "ordering_cost": tot["ordering"],
        "holding_cost": tot["holding"],
        "shortage_cost": tot["shortage"],
        "purchase_cost_reported_separately": tot["purchase"],
        "average_inventory": tot["inv_sum"] / n if n else 0.0,
        "initial_inventory": initial,
        "ending_inventory": on_hand,
        "total_demand": tot["demand"],
        "fulfilled_demand": tot["fulfilled"],
        "unmet_demand": tot["unmet"],
        "fill_rate": tot["fulfilled"] / tot["demand"] if tot["demand"] > 0 else 1.0,
        "cycle_service_level": 1 - cycles_with_stockout / cycles_total,
        "replenishment_cycles": cycles_total,
        "stockout_days": tot["stockout_days"],
        "stockout_events": tot["stockout_events"],
        "number_of_orders": tot["orders"],
        "ordered_units": tot["ordered_units"],
        "days": n,
    }
    m = {k: (float(v) if isinstance(v, (float, np.floating)) else int(v)) for k, v in m.items()}
    return SimResult(policy_key, policy.label, m, _py(policy.params()), _py(traj))


def _py(obj):
    """Convert numpy scalars to plain Python for JSON storage."""
    if isinstance(obj, dict):
        return {k: _py(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_py(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return obj


def compare_policies(train: np.ndarray, test: np.ndarray, cfg: SimConfig,
                     policies: list[str] | None = None, start_dow: int = 0, start_doy: int = 0,
                     keep_trajectory: bool = True) -> dict:
    """Run several policies on the *same* demand, lead times and initial stock."""
    cfg.validate()
    policies = policies or list(POLICIES)
    lead_times = sample_lead_times(len(test), cfg)
    if cfg.initial_inventory is None:
        cfg = SimConfig(**{**asdict(cfg), "initial_inventory": default_initial_inventory(train, cfg)})
    results = [simulate(train, test, p, cfg, lead_times, start_dow, start_doy, keep_trajectory)
               for p in policies]
    return {"config": asdict(cfg), "lead_time_draws": lead_times.tolist(),
            "results": results}
