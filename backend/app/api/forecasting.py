from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..forecasting.models import MODEL_REGISTRY, model_catalog
from ..forecasting.pipeline import MAX_HORIZON, compare_models, forecast_series
from ..models import ForecastRun, Organization
from ..services.inventory import get_product, product_series
from .deps import get_org, require_writer
from .export import csv_response

router = APIRouter(prefix="/forecasting", tags=["forecasting"])


@router.get("/models")
def models():
    return {"items": model_catalog(), "max_horizon": MAX_HORIZON}


class ForecastIn(BaseModel):
    product_id: int
    model: str = "ses"
    horizon: int = Field(30, ge=1, le=MAX_HORIZON)
    n_folds: int = Field(4, ge=2, le=8)
    interval_level: float = Field(0.8, ge=0.5, le=0.99)


def _validate_model(name: str) -> None:
    if name != "auto" and name not in MODEL_REGISTRY:
        raise HTTPException(422, f"Unknown model '{name}'")


@router.post("/run", status_code=201)
async def run(body: ForecastIn, org: Organization = Depends(get_org),
              _: object = Depends(require_writer), db: Session = Depends(get_db)):
    _validate_model(body.model)
    try:
        p = get_product(db, org.id, body.product_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    dates, y = product_series(db, org.id, p.id)
    try:
        res = await run_in_threadpool(forecast_series, dates, y, body.model, body.horizon,
                                      body.n_folds, body.interval_level)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    run = ForecastRun(organization_id=org.id, product_id=p.id, model=res["model"],
                      horizon=body.horizon, params=body.model_dump(),
                      summary=(res["evaluation"] or {}).get("metrics", {}), result=res)
    db.add(run)
    db.commit()
    return {"run_id": run.id, "product": {"id": p.id, "sku": p.sku, "description": p.description},
            "history": [{"date": d.isoformat(), "quantity": float(v)} for d, v in zip(dates, y)],
            **res}


class CompareIn(BaseModel):
    product_id: int
    horizon: int = Field(30, ge=1, le=MAX_HORIZON)
    n_folds: int = Field(4, ge=2, le=8)
    models: list[str] | None = None


@router.post("/compare")
async def compare(body: CompareIn, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    for m in body.models or []:
        _validate_model(m)
    try:
        p = get_product(db, org.id, body.product_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    dates, y = product_series(db, org.id, p.id)
    if not dates:
        raise HTTPException(422, "Product has no history")
    rows = await run_in_threadpool(compare_models, y, dates[0], body.horizon, body.models,
                                   body.n_folds)
    return {"product_id": p.id, "horizon": body.horizon, "n_folds": body.n_folds, "items": rows,
            "note": "Rolling-origin (expanding window) backtest on identical folds for every model."}


@router.get("/runs")
def runs(product_id: int | None = None, org: Organization = Depends(get_org),
         db: Session = Depends(get_db)):
    stmt = select(ForecastRun).where(ForecastRun.organization_id == org.id)
    if product_id:
        stmt = stmt.where(ForecastRun.product_id == product_id)
    rows = db.scalars(stmt.order_by(ForecastRun.created_at.desc()).limit(50)).all()
    return {"items": [{"id": r.id, "product_id": r.product_id, "model": r.model,
                       "horizon": r.horizon, "metrics": r.summary,
                       "created_at": r.created_at.isoformat()} for r in rows]}


@router.get("/runs/{run_id}/export.csv")
def export(run_id: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    r = db.scalar(select(ForecastRun).where(ForecastRun.id == run_id,
                                            ForecastRun.organization_id == org.id))
    if not r:
        raise HTTPException(404, "Run not found")
    rows = [{"date": f["date"], "model": r.model, "point_forecast": f["point"],
             "lower": f["lower"], "upper": f["upper"],
             "interval_level": r.result.get("interval_level")} for f in r.result["forecast"]]
    return csv_response(rows, f"forecast_run_{r.id}.csv")
