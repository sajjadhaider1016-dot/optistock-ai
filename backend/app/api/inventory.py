from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..forecasting.models import MODEL_REGISTRY
from ..models import Dataset, ForecastRun, OptimizationRun, Organization, Product, SimulationRun
from ..services.inventory import get_product, plan_product
from .deps import get_org
from .export import csv_response

router = APIRouter(prefix="/inventory", tags=["inventory"])


def _check(method: str, model: str, sl: float | None, ss_method: str = "empirical"):
    if ss_method not in ("normal", "empirical"):
        raise HTTPException(422, "ss_method must be 'normal' or 'empirical'")
    if method not in ("forecast", "historical"):
        raise HTTPException(422, "method must be 'forecast' or 'historical'")
    if model not in MODEL_REGISTRY:
        raise HTTPException(422, f"Unknown model '{model}'")
    if sl is not None and not (0.5 < sl < 0.9999):
        raise HTTPException(422, "service_level must be in (0.5, 0.9999)")


def all_plans(db: Session, org: Organization, method: str, model: str, sl: float | None,
              limit: int = 300, ss_method: str = "empirical") -> list[dict]:
    prods = db.scalars(select(Product).where(Product.organization_id == org.id,
                                             Product.dataset_id == org.active_dataset_id)
                       .order_by(Product.total_units.desc()).limit(limit)).all()
    out = []
    for p in prods:
        try:
            out.append(plan_product(db, org, p, method, model, sl, ss_method=ss_method))
        except ValueError as exc:
            out.append({"product_id": p.id, "sku": p.sku, "description": p.description,
                        "status": "error", "warnings": [str(exc)]})
    return out


@router.get("/recommendations")
async def recommendations(method: str = "forecast", model: str = "ses",
                          service_level: float | None = None, ss_method: str = "empirical",
                          status: str | None = Query(None, pattern="^(reorder|watch|ok)$"),
                          org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    _check(method, model, service_level, ss_method)
    plans = await run_in_threadpool(all_plans, db, org, method, model, service_level, 300, ss_method)
    if status:
        plans = [p for p in plans if p.get("status") == status]
    return {"items": plans, "method": method, "model": model, "ss_method": ss_method}


@router.get("/recommendations/export.csv")
async def export(method: str = "forecast", model: str = "ses", service_level: float | None = None,
                 ss_method: str = "empirical", org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    _check(method, model, service_level, ss_method)
    plans = await run_in_threadpool(all_plans, db, org, method, model, service_level, 300, ss_method)
    cols = ["sku", "description", "status", "on_hand", "on_order", "backorders",
            "inventory_position", "mean_daily_demand", "lead_time_days", "safety_stock",
            "reorder_point", "eoq", "recommended_qty", "expected_arrival", "order_cost_estimate",
            "service_level", "safety_stock_method", "method", "model"]
    rows = [{c: p.get(c) for c in cols} | {"explanation": " ".join(p.get("explanation", [])),
                                           "warnings": " | ".join(p.get("warnings", []))}
            for p in plans if p.get("status") != "error"]
    return csv_response(rows, "inventory_recommendations.csv")


@router.get("/products/{pid}/plan")
async def product_plan(pid: int, method: str = "forecast", model: str = "ses",
                       service_level: float | None = None, lead_time_days: float | None = None,
                       ss_method: str = "empirical", org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    _check(method, model, service_level, ss_method)
    try:
        p = get_product(db, org.id, pid)
        return await run_in_threadpool(plan_product, db, org, p, method, model, service_level,
                                       lead_time_days, None, None, ss_method)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/summary")
async def summary(org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    """Dashboard KPIs — every number is computed from stored data."""
    ds = db.get(Dataset, org.active_dataset_id) if org.active_dataset_id else None
    if ds is None or ds.organization_id != org.id:
        return {"dataset": None}
    plans = [p for p in await run_in_threadpool(all_plans, db, org, "forecast", "ses", None)
             if p.get("status") != "error"]
    n = len(plans)
    value = sum(p["inventory_value"] for p in plans)
    reorder = [p for p in plans if p["status"] == "reorder"]
    at_risk = [p for p in plans if p["days_of_cover"] is not None
               and p["days_of_cover"] < p["lead_time_days"]]
    wapes = [r.summary.get("wape") for r in db.scalars(
        select(ForecastRun).where(ForecastRun.organization_id == org.id)
        .order_by(ForecastRun.created_at.desc()).limit(20)).all() if r.summary.get("wape") is not None]
    recent = []
    for r in db.scalars(select(ForecastRun).where(ForecastRun.organization_id == org.id)
                        .order_by(ForecastRun.created_at.desc()).limit(5)).all():
        recent.append({"kind": "forecast", "id": r.id, "product_id": r.product_id,
                       "label": f"{MODEL_REGISTRY[r.model].label}, {r.horizon}-day forecast",
                       "created_at": r.created_at.isoformat()})
    for r in db.scalars(select(OptimizationRun).where(OptimizationRun.organization_id == org.id)
                        .order_by(OptimizationRun.created_at.desc()).limit(5)).all():
        recent.append({"kind": "optimization", "id": r.id,
                       "label": f"Replenishment plan: {r.summary.get('products_ordered', 0)} products, "
                                f"spend {r.summary.get('spend', 0):,.2f}",
                       "created_at": r.created_at.isoformat()})
    for r in db.scalars(select(SimulationRun).where(SimulationRun.organization_id == org.id)
                        .order_by(SimulationRun.created_at.desc()).limit(5)).all():
        recent.append({"kind": "simulation", "id": r.id, "product_id": r.product_id,
                       "label": r.summary.get("label", "Policy simulation"),
                       "created_at": r.created_at.isoformat()})
    recent.sort(key=lambda x: x["created_at"], reverse=True)
    classes: dict[str, int] = {}
    for p in db.scalars(select(Product.demand_class).where(Product.organization_id == org.id,
                                                            Product.dataset_id == ds.id)).all():
        classes[p] = classes.get(p, 0) + 1
    return {
        "dataset": {"id": ds.id, "name": ds.name, "source": ds.source,
                    "start_date": ds.start_date.isoformat() if ds.start_date else None,
                    "end_date": ds.end_date.isoformat() if ds.end_date else None},
        "status_counts": {s: sum(1 for p in plans if p["status"] == s) for s in ("reorder", "watch", "ok")},
        "order_value_due": sum(p["order_cost_estimate"] for p in reorder),
        "kpis": {
            "total_products": n,
            "inventory_value": value,
            "products_requiring_reorder": len(reorder),
            "stockout_risk_products": len(at_risk),
            "stockout_risk_definition": "days of cover (on-hand / forecast daily demand) < lead time",
            "avg_forecast_wape_recent_runs": (sum(wapes) / len(wapes)) if wapes else None,
            "forecast_runs_counted": len(wapes),
            "inventory_is_assumed": any(p["assumed_inventory"] for p in plans),
        },
        "demand_classes": classes,
        "top_reorders": sorted(reorder, key=lambda p: p["order_cost_estimate"], reverse=True)[:8],
        "recent_activity": recent[:8],
        "method_note": "SES forecasts; safety stock from the bootstrap distribution of lead-time "
                       "forecast errors at each product's service level.",
    }
