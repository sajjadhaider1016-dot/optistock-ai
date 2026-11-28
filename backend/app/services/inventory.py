"""Inventory planning service: joins DB state with the pure math modules."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..forecasting.evaluation import rolling_origin_backtest
from ..forecasting.models import make_model
from ..forecasting.pipeline import calendar_offsets
from ..inventory import formulas as F
from ..models import InventoryRecord, Organization, Product, PurchaseOrder, SalesTransaction


def product_series(db: Session, org_id: int, product_id: int) -> tuple[list[date], np.ndarray]:
    rows = db.execute(select(SalesTransaction.date, SalesTransaction.quantity)
                      .where(SalesTransaction.organization_id == org_id,
                             SalesTransaction.product_id == product_id)
                      .order_by(SalesTransaction.date)).all()
    return [r[0] for r in rows], np.array([r[1] for r in rows], float)


def get_product(db: Session, org_id: int, product_id: int) -> Product:
    p = db.scalar(select(Product).where(Product.id == product_id, Product.organization_id == org_id))
    if p is None:
        raise LookupError("Product not found")
    return p


def latest_inventory(db: Session, org_id: int, product_id: int) -> InventoryRecord | None:
    return db.scalar(select(InventoryRecord).where(InventoryRecord.organization_id == org_id,
                                                   InventoryRecord.product_id == product_id)
                     .order_by(InventoryRecord.as_of.desc(), InventoryRecord.id.desc()).limit(1))


def open_order_qty(db: Session, org_id: int, product_id: int) -> float:
    rows = db.scalars(select(PurchaseOrder.quantity).where(
        PurchaseOrder.organization_id == org_id, PurchaseOrder.product_id == product_id,
        PurchaseOrder.status == "open")).all()
    return float(sum(rows))


@lru_cache(maxsize=4096)
def _forecast_stats(key: tuple, y_bytes: bytes, model: str, L: int, dow: int, doy: int) -> tuple:
    """Cached: (lead-time demand forecast, mean daily forecast, residual σ, backtest MAE,
    time-ordered backtest errors)."""
    y = np.frombuffer(y_bytes, dtype=float)
    fitted = make_model(model).fit(y, start_dow=dow, start_doy=doy)
    horizon = max(L, 30)
    fc = np.maximum(fitted.predict(horizon), 0.0)
    try:
        bt = rolling_origin_backtest(y, model, horizon=14, n_folds=4, start_dow=dow,
                                     start_doy=doy, min_train=60)
        res = [r for s in bt.residuals_by_step for r in s]
        sigma = float(np.std(res, ddof=1)) if len(res) > 2 else float(np.std(y))
        mae = bt.aggregate.get("mae")
        errors = tuple(a - p for f in bt.folds for a, p in zip(f.actual, f.forecast))
    except ValueError:
        sigma, mae = float(np.std(y)), None
        errors = tuple(y - y.mean())
    return float(fc[:L].sum()), float(fc[:30].mean()), sigma, mae, errors


def plan_product(db: Session, org: Organization, p: Product, method: str = "forecast",
                 model: str = "ses", service_level: float | None = None,
                 lead_time_days: float | None = None, budget: float | None = None,
                 free_capacity: float | None = None, ss_method: str = "empirical") -> dict:
    dates, y = product_series(db, org.id, p.id)
    inv = latest_inventory(db, org.id, p.id)
    on_hand = inv.on_hand if inv else 0.0
    backorders = inv.backorders if inv else 0.0
    on_order = open_order_qty(db, org.id, p.id)
    sl = service_level or p.service_level
    L = lead_time_days if lead_time_days is not None else p.lead_time_days
    L_int = max(1, int(round(L)))
    z = F.z_value(sl)
    warnings: list[str] = []
    if len(y) == 0:
        raise ValueError("Product has no sales history.")
    mu_hist = float(np.mean(y))
    sd_hist = float(np.std(y, ddof=1)) if len(y) > 1 else 0.0
    forecast_mae = None
    if method == "forecast":
        dow, doy = calendar_offsets(dates[0])
        ltd, mean_rate, sigma, forecast_mae, errors = _forecast_stats(
            (p.id, len(y)), y.astype(float).tobytes(), model, L_int, dow, doy)
        deviations = np.asarray(errors, float)
        sigma_basis = "rolling-origin forecast errors"
    else:
        ltd, mean_rate, sigma = mu_hist * L, mu_hist, sd_hist
        recent = y[-365:]
        deviations = recent - recent.mean()
        sigma_basis = "historical daily demand"
    ss, ss_used, ss_warn = F.protection_stock(ss_method, sl, L, p.lead_time_std_days, sigma, mean_rate,
                                              deviations, y[-365:], seed=p.id)
    warnings += ss_warn
    rop = F.reorder_point(ltd, ss)
    annual = mean_rate * F.DAYS_PER_YEAR
    H = p.holding_cost_annual
    try:
        eoq_res = F.eoq(annual, p.ordering_cost, H)
        Q = eoq_res.value
        warnings += eoq_res.warnings
    except F.InventoryInputError as exc:
        Q = 0.0
        warnings.append(str(exc))
    ip = F.inventory_position(on_hand, on_order, backorders)
    dec = F.recommend_order(ip, rop, Q, p.moq, p.pack_size, p.unit_cost, budget,
                            p.unit_volume, free_capacity)
    warnings += dec.warnings
    if ss_used == "normal":
        warnings += F.normality_warnings(mean_rate, sigma, L, p.zero_share)
    sigma_L = F.lead_time_demand_sigma(sigma, L, p.lead_time_std_days, mean_rate)
    cost = F.expected_annual_cost(annual, max(Q, 1e-9) if Q > 0 else 0.0, p.ordering_cost, H, ss,
                                  sigma_L, z, p.shortage_cost, p.unit_cost)
    as_of = (inv.as_of if inv else (dates[-1] if dates else date.today()))
    days_of_cover = on_hand / mean_rate if mean_rate > 0 else None
    status = ("reorder" if dec.reorder_triggered else
              "watch" if ip <= rop + 0.5 * Q else "ok")
    return {
        "product_id": p.id, "sku": p.sku, "description": p.description,
        "method": method, "model": model if method == "forecast" else None,
        "service_level": sl, "z": z, "lead_time_days": L, "lead_time_std_days": p.lead_time_std_days,
        "on_hand": on_hand, "on_order": on_order, "backorders": backorders,
        "inventory_position": ip, "as_of": as_of.isoformat(),
        "mean_daily_demand": mean_rate, "historical_mean_daily": mu_hist,
        "sigma_daily": sigma, "sigma_basis": sigma_basis, "forecast_mae": forecast_mae,
        "safety_stock_method": ss_used,
        "lead_time_demand": ltd, "safety_stock": ss, "reorder_point": rop, "eoq": Q,
        "recommended_qty": dec.quantity, "unconstrained_qty": dec.unconstrained_quantity,
        "reorder_triggered": dec.reorder_triggered, "status": status,
        "expected_arrival": (as_of + timedelta(days=L_int)).isoformat() if dec.quantity > 0 else None,
        "order_cost_estimate": dec.quantity * p.unit_cost + (p.ordering_cost if dec.quantity > 0 else 0),
        "expected_annual_cost": cost.as_dict(),
        "expected_fill_rate": F.expected_fill_rate(Q, sigma_L, z) if Q > 0 else None,
        "days_of_cover": days_of_cover,
        "inventory_value": on_hand * p.unit_cost,
        "explanation": dec.explanation, "binding_constraints": dec.binding_constraints,
        "warnings": list(dict.fromkeys(warnings)),
        "assumed_parameters": p.params_assumed, "assumed_inventory": bool(inv and inv.is_assumed),
        "costs": {"unit_cost": p.unit_cost, "ordering_cost": p.ordering_cost,
                  "holding_cost_annual": H, "shortage_cost": p.shortage_cost},
    }
