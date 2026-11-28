from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models import OptimizationRun, Organization, Product
from ..optimization.lab import LabInput, run_lab
from ..optimization.milp import ProductInput, solve
from ..services.inventory import get_product, product_series
from .deps import get_org, require_writer
from .export import csv_response
from .inventory import _check, all_plans

router = APIRouter(prefix="/optimization", tags=["optimization"])


class PlanIn(BaseModel):
    method: str = "forecast"
    model: str = "ses"
    service_level: float | None = Field(None, gt=0.5, lt=0.9999)
    budget: float | None = Field(None, ge=0)
    capacity: float | None = Field(None, ge=0)
    ss_method: str = Field("empirical", pattern="^(normal|empirical)$")
    save_as_default: bool = False


@router.post("/plan", status_code=201)
async def plan(body: PlanIn, org: Organization = Depends(get_org),
               _: object = Depends(require_writer), db: Session = Depends(get_db)):
    _check(body.method, body.model, body.service_level)
    plans = [p for p in await run_in_threadpool(all_plans, db, org, body.method, body.model,
                                                body.service_level, 300, body.ss_method)
             if p.get("status") != "error"]
    prods = {p.id: p for p in db.scalars(select(Product).where(
        Product.organization_id == org.id, Product.dataset_id == org.active_dataset_id)).all()}
    inputs = []
    for pl in plans:
        pr = prods[pl["product_id"]]
        inputs.append(ProductInput(
            product_id=str(pr.id), inventory_position=pl["inventory_position"],
            reorder_point=pl["reorder_point"], eoq=pl["eoq"], daily_demand=pl["mean_daily_demand"],
            ordering_cost=pr.ordering_cost, holding_cost_annual=pr.holding_cost_annual,
            unit_cost=pr.unit_cost, shortage_cost=pr.shortage_cost, moq=pr.moq,
            pack_size=pr.pack_size, unit_volume=pr.unit_volume))
    budget = body.budget if body.budget is not None else org.purchasing_budget
    capacity = body.capacity if body.capacity is not None else org.storage_capacity
    res = await run_in_threadpool(solve, inputs, budget, capacity)
    by_id = {str(p["product_id"]): p for p in plans}
    for row in res["plans"]:
        pl = by_id[row["product_id"]]
        row.update({"sku": pl["sku"], "description": pl["description"],
                    "inventory_position": pl["inventory_position"],
                    "forecast_daily_demand": pl["mean_daily_demand"],
                    "safety_stock": pl["safety_stock"], "reorder_point": pl["reorder_point"],
                    "eoq": pl["eoq"], "expected_arrival": pl["expected_arrival"] if row["quantity"] > 0 else None,
                    "lead_time_days": pl["lead_time_days"],
                    "warnings": row["warnings"] + [w for w in pl["warnings"] if w not in row["warnings"]]})
    if body.save_as_default:
        org.purchasing_budget, org.storage_capacity = budget, capacity
    run = OptimizationRun(organization_id=org.id, params=body.model_dump() | {
        "budget": budget, "capacity": capacity}, summary=res["totals"], result=res)
    db.add(run)
    db.commit()
    return {"run_id": run.id, **res}


@router.get("/runs/{run_id}/export.csv")
def export(run_id: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    r = db.scalar(select(OptimizationRun).where(OptimizationRun.id == run_id,
                                                OptimizationRun.organization_id == org.id))
    if not r:
        raise HTTPException(404, "Run not found")
    rows = [{"sku": p.get("sku"), "description": p.get("description"),
             "inventory_position": p.get("inventory_position"),
             "forecast_daily_demand": p.get("forecast_daily_demand"),
             "safety_stock": p.get("safety_stock"), "reorder_point": p.get("reorder_point"),
             "recommended_qty": p["quantity"], "unconstrained_qty": p["unconstrained_quantity"],
             "expected_arrival": p.get("expected_arrival"),
             "purchase_cost": p["cost_estimate"]["purchase"],
             "explanation": " ".join(p["explanation"]), "warnings": " | ".join(p["warnings"])}
            for p in r.result["plans"]]
    return csv_response(rows, f"replenishment_plan_{r.id}.csv")


class LabIn(BaseModel):
    product_id: int | None = None
    mean_daily: float | None = Field(None, ge=0, le=1e6)
    std_daily: float | None = Field(None, ge=0, le=1e6)
    demand_multiplier: float = Field(1.0, gt=0, le=5)
    lead_time_days: float = Field(7, ge=1, le=120)
    lead_time_std_days: float = Field(0, ge=0, le=30)
    service_level: float = Field(0.95, gt=0.5, lt=0.9999)
    ordering_cost: float = Field(25, ge=0, le=1e6)
    holding_cost_annual: float = Field(1.0, gt=0, le=1e6)
    shortage_cost: float = Field(2.0, ge=0, le=1e6)
    unit_cost: float = Field(2.0, ge=0, le=1e6)
    capacity_units: float | None = Field(None, ge=0)
    budget_per_order: float | None = Field(None, ge=0)
    simulate: bool = True
    forecaster: str = "ses"
    safety_stock_method: str = Field("empirical", pattern="^(normal|empirical)$")


@router.post("/lab")
async def lab(body: LabIn, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    history = None
    if body.product_id is not None:
        try:
            get_product(db, org.id, body.product_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        dates, y = product_series(db, org.id, body.product_id)
        history = (dates, y)
    elif body.mean_daily is None:
        raise HTTPException(422, "Provide product_id or mean_daily")
    try:
        return await run_in_threadpool(run_lab, LabInput(**body.model_dump(exclude={"product_id"})),
                                       history)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
