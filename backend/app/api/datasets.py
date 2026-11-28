from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..data.pipeline import CANONICAL, REQUIRED, DataValidationError, detect_columns, preview, read_table
from ..models import Dataset, Organization, Product
from ..services import datasets as svc
from .deps import get_org, require_writer

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _out(d: Dataset, active_id: int | None) -> dict:
    return {"id": d.id, "name": d.name, "source": d.source, "source_detail": d.source_detail,
            "filename": d.filename, "status": d.status, "n_products": d.n_products,
            "start_date": d.start_date.isoformat() if d.start_date else None,
            "end_date": d.end_date.isoformat() if d.end_date else None,
            "version": d.version, "currency": d.currency, "created_at": d.created_at.isoformat(),
            "is_active": d.id == active_id}


async def _read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit")
    if not data:
        raise HTTPException(422, "Empty file")
    return data


def _safe_name(name: str | None) -> str:
    # never use client file names as paths; keep only a display-safe basename
    base = (name or "upload").replace("\\", "/").split("/")[-1]
    return "".join(ch for ch in base if ch.isalnum() or ch in "._- ")[:120] or "upload"


@router.get("")
def list_datasets(org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    rows = db.scalars(select(Dataset).where(Dataset.organization_id == org.id)
                      .order_by(Dataset.created_at.desc())).all()
    return {"items": [_out(d, org.active_dataset_id) for d in rows]}


@router.get("/public/uci-quality")
def public_uci_quality():
    """Public data-quality report of the processed UCI sample (no tenant data)."""
    path = get_settings().datasets_dir / svc.UCI_REPORT
    if not path.is_file():
        raise HTTPException(404, "Processed UCI dataset not found; run scripts/prepare_uci.py")
    r = json.loads(path.read_text(encoding="utf-8"))
    keys = ("rows_total", "rows_used", "flag_counts", "date_range", "products", "source", "doi",
            "license", "top_n_exported", "calendar_days_without_any_sales",
            "all_products_demand_classes", "exported_products_demand_classes")
    return {k: r.get(k) for k in keys}


@router.get("/{dataset_id}")
def get_dataset(dataset_id: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    d = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.organization_id == org.id))
    if not d:
        raise HTTPException(404, "Dataset not found")
    return {**_out(d, org.active_dataset_id), "quality_report": d.quality_report,
            "column_mapping": d.column_mapping}


@router.post("/preview")
async def preview_upload(file: UploadFile = File(...), _: object = Depends(require_writer)):
    data = await _read_upload(file)
    name = _safe_name(file.filename)
    try:
        df = read_table(data, name)
    except DataValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"filename": name, "rows": int(len(df)), "columns": list(map(str, df.columns)),
            "detected_mapping": detect_columns(list(df.columns)), "canonical": CANONICAL,
            "required": REQUIRED, "preview": preview(df, 15)}


@router.post("/upload", status_code=201)
async def upload(file: UploadFile = File(...), name: str = Form(""), mapping: str = Form(""),
                 max_products: int = Form(100), currency: str = Form(""),
                 org: Organization = Depends(get_org),
                 _: object = Depends(require_writer), db: Session = Depends(get_db)):
    data = await _read_upload(file)
    fname = _safe_name(file.filename)
    try:
        m = json.loads(mapping) if mapping else None
        if m is not None and (not isinstance(m, dict) or
                              not all(isinstance(k, str) and (v is None or isinstance(v, str))
                                      for k, v in m.items())):
            raise DataValidationError("mapping must be a JSON object of strings")
        df = read_table(data, fname)
        if currency and currency not in svc.CURRENCIES:
            raise DataValidationError(f"currency must be one of {sorted(svc.CURRENCIES)}")
        ds = svc.import_transactions(db, org, df, name or fname, fname, m,
                                     max_products=max(1, min(max_products, 300)),
                                     currency=currency or None)
    except (DataValidationError, json.JSONDecodeError) as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    return {**_out(ds, org.active_dataset_id), "quality_report": ds.quality_report}


class SampleIn(BaseModel):
    kind: str = "uci"  # uci | synthetic


@router.post("/sample", status_code=201)
def load_sample(body: SampleIn, org: Organization = Depends(get_org),
                _: object = Depends(require_writer), db: Session = Depends(get_db)):
    if body.kind == "uci":
        ds = svc.load_uci_sample(db, org)
    elif body.kind == "synthetic":
        ds = svc.load_synthetic_sample(db, org)
    else:
        raise HTTPException(422, "kind must be 'uci' or 'synthetic'")
    return _out(ds, org.active_dataset_id)


@router.post("/{dataset_id}/activate")
def activate(dataset_id: int, org: Organization = Depends(get_org),
             _: object = Depends(require_writer), db: Session = Depends(get_db)):
    d = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.organization_id == org.id))
    if not d:
        raise HTTPException(404, "Dataset not found")
    org.active_dataset_id = d.id
    db.commit()
    return _out(d, org.active_dataset_id)


@router.delete("/{dataset_id}")
def remove(dataset_id: int, org: Organization = Depends(get_org),
           _: object = Depends(require_writer), db: Session = Depends(get_db)):
    try:
        svc.delete_dataset(db, org, dataset_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.get("/{dataset_id}/demand-ranking")
def demand_ranking(dataset_id: int, limit: int = 20, org: Organization = Depends(get_org),
                   db: Session = Depends(get_db)):
    rows = db.execute(select(Product.id, Product.sku, Product.description, Product.total_units,
                             Product.demand_class)
                      .where(Product.organization_id == org.id, Product.dataset_id == dataset_id)
                      .order_by(Product.total_units.desc()).limit(max(1, min(limit, 100)))).all()
    total = db.scalar(select(func.sum(Product.total_units)).where(
        Product.organization_id == org.id, Product.dataset_id == dataset_id)) or 0
    return {"total_units": total, "items": [
        {"id": r[0], "sku": r[1], "description": r[2], "total_units": r[3], "demand_class": r[4]}
        for r in rows]}
