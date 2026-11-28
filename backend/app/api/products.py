from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models import InventoryRecord, Organization, Product, PurchaseOrder
from ..services import parameters as param_svc
from ..services.inventory import latest_inventory, open_order_qty, product_series
from .deps import get_org, require_writer
from .export import csv_response

router = APIRouter(prefix="/products", tags=["products"])


def product_out(p: Product) -> dict:
    return {"id": p.id, "sku": p.sku, "description": p.description, "dataset_id": p.dataset_id,
            "unit_cost": p.unit_cost, "ordering_cost": p.ordering_cost,
            "holding_rate_annual": p.holding_rate_annual, "holding_cost_annual": p.holding_cost_annual,
            "shortage_cost": p.shortage_cost, "lead_time_days": p.lead_time_days,
            "lead_time_std_days": p.lead_time_std_days, "moq": p.moq, "pack_size": p.pack_size,
            "unit_volume": p.unit_volume, "service_level": p.service_level,
            "demand_class": p.demand_class, "total_units": p.total_units,
            "mean_daily": p.mean_daily, "std_daily": p.std_daily, "zero_share": p.zero_share,
            "params_assumed": p.params_assumed}


def _get(db: Session, org: Organization, pid: int) -> Product:
    p = db.scalar(select(Product).where(Product.id == pid, Product.organization_id == org.id))
    if not p:
        raise HTTPException(404, "Product not found")
    return p


@router.get("/parameters/template.csv")
def parameters_template(org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    """Current stock & parameters for every product — edit and re-upload."""
    rows = param_svc.export_rows(db, org)
    if not rows:
        rows = [dict.fromkeys(param_svc.COLUMNS, "")]
    return csv_response(rows, "optistock_stock_and_parameters.csv")


@router.post("/parameters/import")
async def parameters_import(file: UploadFile = File(...), dry_run: bool = Form(False),
                            org: Organization = Depends(get_org), _: object = Depends(require_writer),
                            db: Session = Depends(get_db)):
    from ..data.pipeline import DataValidationError, read_table
    from .datasets import _read_upload, _safe_name

    data = await _read_upload(file)
    try:
        df = read_table(data, _safe_name(file.filename))
        return param_svc.import_parameters(db, org, df, dry_run=dry_run)
    except (DataValidationError, ValueError) as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("")
def list_products(q: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                  dataset_id: int | None = None, org: Organization = Depends(get_org),
                  db: Session = Depends(get_db)):
    ds = dataset_id or org.active_dataset_id
    stmt = select(Product).where(Product.organization_id == org.id, Product.dataset_id == ds)
    if q:
        like = f"%{q[:64]}%"
        stmt = stmt.where(or_(Product.sku.ilike(like), Product.description.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Product.total_units.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [product_out(p) for p in rows], "page": page, "page_size": page_size,
            "total": total}


@router.get("/{pid}")
def get_product(pid: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    p = _get(db, org, pid)
    inv = latest_inventory(db, org.id, p.id)
    return {**product_out(p), "inventory": None if not inv else {
        "on_hand": inv.on_hand, "backorders": inv.backorders, "as_of": inv.as_of.isoformat(),
        "is_assumed": inv.is_assumed}, "on_order": open_order_qty(db, org.id, p.id)}


@router.get("/{pid}/series")
def series(pid: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    _get(db, org, pid)
    dates, y = product_series(db, org.id, pid)
    return {"items": [{"date": d.isoformat(), "quantity": float(v)} for d, v in zip(dates, y)]}


class ProductUpdate(BaseModel):
    unit_cost: float | None = Field(None, ge=0)
    ordering_cost: float | None = Field(None, ge=0)
    holding_rate_annual: float | None = Field(None, gt=0, le=5)
    shortage_cost: float | None = Field(None, ge=0)
    lead_time_days: float | None = Field(None, ge=1, le=180)
    lead_time_std_days: float | None = Field(None, ge=0, le=60)
    moq: float | None = Field(None, ge=0)
    pack_size: int | None = Field(None, ge=1, le=100000)
    unit_volume: float | None = Field(None, ge=0)
    service_level: float | None = Field(None, gt=0.5, lt=0.9999)


@router.patch("/{pid}")
def update_product(pid: int, body: ProductUpdate, org: Organization = Depends(get_org),
                   _: object = Depends(require_writer), db: Session = Depends(get_db)):
    p = _get(db, org, pid)
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(p, k, v)
    if changes:
        p.params_assumed = False
    db.commit()
    return product_out(p)


class InventoryUpdate(BaseModel):
    on_hand: float = Field(ge=0)
    backorders: float = Field(0, ge=0)
    as_of: date | None = None


@router.put("/{pid}/inventory")
def set_inventory(pid: int, body: InventoryUpdate, org: Organization = Depends(get_org),
                  _: object = Depends(require_writer), db: Session = Depends(get_db)):
    p = _get(db, org, pid)
    prev = latest_inventory(db, org.id, p.id)
    rec = InventoryRecord(organization_id=org.id, product_id=p.id,
                          as_of=body.as_of or (prev.as_of if prev else date.today()),
                          on_hand=body.on_hand, backorders=body.backorders, is_assumed=False)
    db.add(rec)
    db.commit()
    return {"on_hand": rec.on_hand, "backorders": rec.backorders, "as_of": rec.as_of.isoformat()}


class POCreate(BaseModel):
    quantity: float = Field(gt=0)
    order_date: date | None = None


@router.get("/{pid}/purchase-orders")
def list_pos(pid: int, org: Organization = Depends(get_org), db: Session = Depends(get_db)):
    _get(db, org, pid)
    rows = db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == org.id,
                                                  PurchaseOrder.product_id == pid)
                      .order_by(PurchaseOrder.order_date.desc())).all()
    return {"items": [{"id": r.id, "quantity": r.quantity, "order_date": r.order_date.isoformat(),
                       "expected_arrival": r.expected_arrival.isoformat(), "status": r.status}
                      for r in rows]}


@router.post("/{pid}/purchase-orders", status_code=201)
def create_po(pid: int, body: POCreate, org: Organization = Depends(get_org),
              _: object = Depends(require_writer), db: Session = Depends(get_db)):
    p = _get(db, org, pid)
    inv = latest_inventory(db, org.id, p.id)
    od = body.order_date or (inv.as_of if inv else date.today())
    po = PurchaseOrder(organization_id=org.id, product_id=p.id, quantity=body.quantity,
                       order_date=od, expected_arrival=od + timedelta(days=round(p.lead_time_days)))
    db.add(po)
    db.commit()
    return {"id": po.id, "quantity": po.quantity, "order_date": po.order_date.isoformat(),
            "expected_arrival": po.expected_arrival.isoformat(), "status": po.status}


@router.post("/{pid}/purchase-orders/{po_id}/status")
def po_status(pid: int, po_id: int, status: str, org: Organization = Depends(get_org),
              _: object = Depends(require_writer), db: Session = Depends(get_db)):
    if status not in ("received", "cancelled", "open"):
        raise HTTPException(422, "status must be open, received or cancelled")
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.product_id == pid,
                                               PurchaseOrder.organization_id == org.id))
    if not po:
        raise HTTPException(404, "Purchase order not found")
    if status == "received" and po.status == "open":
        inv = latest_inventory(db, org.id, pid)
        db.add(InventoryRecord(organization_id=org.id, product_id=pid,
                               as_of=max(po.expected_arrival, inv.as_of if inv else po.expected_arrival),
                               on_hand=(inv.on_hand if inv else 0) + po.quantity,
                               backorders=inv.backorders if inv else 0, is_assumed=False))
    po.status = status
    db.commit()
    return {"id": po.id, "status": po.status}
