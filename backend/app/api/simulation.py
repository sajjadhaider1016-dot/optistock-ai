from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..data.synthetic import SCENARIOS, generate
from ..forecasting.models import MODEL_REGISTRY
from ..models import Organization, SimulationRun
from ..services.inventory import get_product, product_series
from ..simulation.engine import POLICIES, SimConfig, compare_policies
from .deps import get_org, require_writer
from .export import csv_response

router = APIRouter(prefix="/simulation", tags=["simulation"])
MAX_SIM_DAYS = 1500


class SimIn(BaseModel):
    product_id: int | None = None
    scenario: str | None = None
    train_fraction: float = Field(0.5, ge=0.2, le=0.8)
    policies: list[str] | None = None
    lead_time_days: int | None = Field(None, ge=1, le=120)
    lead_time_std_days: float | None = Field(None, ge=0, le=30)
    service_level: float | None = Field(None, gt=0.5, lt=0.9999)
    ordering_cost: float | None = Field(None, ge=0)
    holding_cost_annual: float | None = Field(None, gt=0)
    shortage_cost: float | None = Field(None, ge=0)
    unmet_mode: str = Field("lost_sales", pattern="^(lost_sales|backorder)$")
    forecaster: str = "ses"
    baseline_review_days: int = Field(14, ge=1, le=90)
    dynamic_refit_every: int = Field(7, ge=1, le=60)
    seed: int = Field(42, ge=0, le=2**31)
    safety_stock_method: str = Field("empirical", pattern="^(normal|empirical)$")


def _run(body: SimIn, dates: list[date], y: np.ndarray, defaults: dict) -> dict:
    split = int(len(y) * body.train_fraction)
    if split < 90 or len(y) - split < 30:
        raise ValueError("Need ≥ 90 training days and ≥ 30 evaluation days.")
    cfg = SimConfig(
        lead_time_days=body.lead_time_days or int(round(defaults["lead_time_days"])),
        lead_time_std_days=body.lead_time_std_days if body.lead_time_std_days is not None else defaults["lead_time_std_days"],
        service_level=body.service_level or defaults["service_level"],
        ordering_cost=body.ordering_cost if body.ordering_cost is not None else defaults["ordering_cost"],
        holding_cost_annual=body.holding_cost_annual or defaults["holding_cost_annual"],
        shortage_cost=body.shortage_cost if body.shortage_cost is not None else defaults["shortage_cost"],
        unit_cost=defaults["unit_cost"], moq=defaults.get("moq", 0), pack_size=defaults.get("pack_size", 1),
        unmet_mode=body.unmet_mode, forecaster=body.forecaster,
        baseline_review_days=body.baseline_review_days,
        dynamic_refit_every=body.dynamic_refit_every, seed=body.seed,
        safety_stock_method=body.safety_stock_method)
    comp = compare_policies(y[:split], y[split:], cfg, body.policies, start_dow=dates[0].weekday(),
                            start_doy=dates[0].timetuple().tm_yday - 1)
    test_dates = [(dates[split] + timedelta(days=i)).isoformat() for i in range(len(y) - split)]
    return {"config": comp["config"], "train_period": {"start": dates[0].isoformat(),
                                                       "end": dates[split - 1].isoformat()},
            "test_period": {"start": test_dates[0], "end": test_dates[-1], "days": len(test_dates)},
            "lead_time_draws": comp["lead_time_draws"],
            "policies": [{"policy": r.policy, "label": r.label, "metrics": r.metrics, "params": r.params,
                          "trajectory": [{**t, "date": test_dates[t["day"]]} for t in r.trajectory]}
                         for r in comp["results"]],
            "fairness": "All policies used the identical demand sequence, initial inventory, "
                        "lead-time draws and cost parameters."}


@router.get("/options")
def options():
    return {"policies": {k: v.label for k, v in POLICIES.items()}, "scenarios": SCENARIOS,
            "forecasters": [k for k in MODEL_REGISTRY]}


@router.post("/run", status_code=201)
async def run(body: SimIn, org: Organization = Depends(get_org), _: object = Depends(require_writer),
              db: Session = Depends(get_db)):
    if body.forecaster not in MODEL_REGISTRY:
        raise HTTPException(422, "Unknown forecaster")
    if body.policies and any(p not in POLICIES for p in body.policies):
        raise HTTPException(422, f"Policies must be among {list(POLICIES)}")
    if body.product_id is not None:
        try:
            p = get_product(db, org.id, body.product_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        dates, y = product_series(db, org.id, p.id)
        defaults = {"lead_time_days": p.lead_time_days, "lead_time_std_days": p.lead_time_std_days,
                    "service_level": p.service_level, "ordering_cost": p.ordering_cost,
                    "holding_cost_annual": p.holding_cost_annual, "shortage_cost": p.shortage_cost,
                    "unit_cost": p.unit_cost, "moq": p.moq, "pack_size": p.pack_size}
        label = f"Simulation: {p.sku}"
        source = "product_history"
    elif body.scenario:
        if body.scenario not in SCENARIOS:
            raise HTTPException(422, f"Unknown scenario. Options: {list(SCENARIOS)}")
        df = generate(body.scenario, 730, seed=body.seed)
        dates, y = [d.date() for d in df["date"]], df["quantity"].to_numpy(float)
        defaults = {"lead_time_days": 7, "lead_time_std_days": 0, "service_level": 0.95,
                    "ordering_cost": 25, "holding_cost_annual": 1.0, "shortage_cost": 2.0,
                    "unit_cost": 4.0}
        p = None
        label = f"Simulation: synthetic '{body.scenario}'"
        source = "synthetic"
    else:
        raise HTTPException(422, "Provide product_id or scenario")
    if len(y) > MAX_SIM_DAYS:
        dates, y = dates[-MAX_SIM_DAYS:], y[-MAX_SIM_DAYS:]
    try:
        res = await run_in_threadpool(_run, body, dates, y, defaults)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    res["demand_source"] = source
    summary = {"label": label, "source": source,
               "policies": {pp["policy"]: {k: pp["metrics"][k] for k in
                                           ("total_cost", "fill_rate", "cycle_service_level",
                                            "stockout_days", "average_inventory")}
                            for pp in res["policies"]}}
    run = SimulationRun(organization_id=org.id, product_id=p.id if p else None,
                        params=body.model_dump(), summary=summary, result=res)
    db.add(run)
    db.commit()
    return {"run_id": run.id, "label": label, **res}


@router.get("/runs")
def runs(org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    rows = db.scalars(select(SimulationRun).where(SimulationRun.organization_id == org.id)
                      .order_by(SimulationRun.created_at.desc()).limit(50)).all()
    return {"items": [{"id": r.id, "product_id": r.product_id, "summary": r.summary,
                       "params": r.params, "created_at": r.created_at.isoformat()} for r in rows]}


@router.get("/runs/{run_id}")
def get_run(run_id: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    r = db.scalar(select(SimulationRun).where(SimulationRun.id == run_id,
                                              SimulationRun.organization_id == org.id))
    if not r:
        raise HTTPException(404, "Run not found")
    return {"run_id": r.id, "label": r.summary.get("label"), **r.result}


@router.get("/runs/{run_id}/export.csv")
def export(run_id: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    r = db.scalar(select(SimulationRun).where(SimulationRun.id == run_id,
                                              SimulationRun.organization_id == org.id))
    if not r:
        raise HTTPException(404, "Run not found")
    rows = []
    for pol in r.result["policies"]:
        for t in pol["trajectory"]:
            rows.append({"policy": pol["policy"], **t})
    return csv_response(rows, f"simulation_run_{r.id}.csv")
