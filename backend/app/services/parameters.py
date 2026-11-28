"""Bulk import/export of per-product operating parameters and stock levels.

This is how a real business replaces the documented assumptions with its own
numbers: download the template (pre-filled with current values), edit it in
Excel, upload it. Every row is validated; invalid cells are reported with the
row number and never applied partially.
"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import InventoryRecord, Organization, Product
from .inventory import latest_inventory

# column → (attribute or None for stock fields, min, max, integer?)
FIELDS: dict[str, tuple[str | None, float, float, bool]] = {
    "on_hand": (None, 0, 1e9, False),
    "backorders": (None, 0, 1e9, False),
    "unit_cost": ("unit_cost", 0, 1e7, False),
    "ordering_cost": ("ordering_cost", 0, 1e7, False),
    "holding_rate_annual": ("holding_rate_annual", 1e-6, 5, False),
    "shortage_cost": ("shortage_cost", 0, 1e7, False),
    "lead_time_days": ("lead_time_days", 1, 180, False),
    "lead_time_std_days": ("lead_time_std_days", 0, 60, False),
    "moq": ("moq", 0, 1e9, False),
    "pack_size": ("pack_size", 1, 1e6, True),
    "unit_volume": ("unit_volume", 0, 1e3, False),
    "service_level": ("service_level", 0.5001, 0.9999, False),
}
COLUMNS = ["sku", "description", *FIELDS]


def export_rows(db: Session, org: Organization) -> list[dict]:
    prods = db.scalars(select(Product).where(Product.organization_id == org.id,
                                             Product.dataset_id == org.active_dataset_id)
                       .order_by(Product.total_units.desc())).all()
    rows = []
    for p in prods:
        inv = latest_inventory(db, org.id, p.id)
        row = {"sku": p.sku, "description": p.description,
               "on_hand": inv.on_hand if inv else 0.0, "backorders": inv.backorders if inv else 0.0}
        for col, (attr, *_rest) in FIELDS.items():
            if attr:
                row[col] = getattr(p, attr)
        rows.append(row)
    return rows


def _num(v) -> float | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = str(v).strip().replace(",", "")
    if s == "":
        return None
    return float(s)


def import_parameters(db: Session, org: Organization, df: pd.DataFrame, dry_run: bool = False,
                      as_of: date | None = None) -> dict:
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "sku" not in df.columns:
        raise ValueError("The file needs a 'sku' column. Download the template to see the format.")
    known = [c for c in df.columns if c in FIELDS]
    if not known:
        raise ValueError(f"No recognised parameter columns. Expected any of: {', '.join(FIELDS)}")
    prods = {p.sku: p for p in db.scalars(select(Product).where(
        Product.organization_id == org.id, Product.dataset_id == org.active_dataset_id)).all()}
    errors: list[dict] = []
    unknown: list[str] = []
    planned: list[tuple[Product, dict]] = []
    seen: set[str] = set()
    for i, rec in enumerate(df.to_dict("records"), start=2):  # row 1 = header
        sku = str(rec.get("sku") or "").strip()
        if not sku:
            continue
        if sku in seen:
            errors.append({"row": i, "sku": sku, "field": "sku", "message": "duplicate SKU in file"})
            continue
        seen.add(sku)
        p = prods.get(sku)
        if p is None:
            unknown.append(sku)
            continue
        changes: dict = {}
        row_ok = True
        for col in known:
            try:
                v = _num(rec.get(col))
            except ValueError:
                errors.append({"row": i, "sku": sku, "field": col, "message": f"not a number: {rec.get(col)!r}"})
                row_ok = False
                continue
            if v is None:
                continue
            _attr, lo, hi, is_int = FIELDS[col]
            if col == "service_level" and v > 1:
                v = v / 100.0  # accept 95 as 95 %
            if not (lo <= v <= hi):
                errors.append({"row": i, "sku": sku, "field": col, "message": f"must be between {lo:g} and {hi:g}"})
                row_ok = False
                continue
            if is_int and v != int(v):
                errors.append({"row": i, "sku": sku, "field": col, "message": "must be a whole number"})
                row_ok = False
                continue
            changes[col] = int(v) if is_int else v
        if row_ok and changes:
            planned.append((p, changes))
    if errors or dry_run:
        return {"applied": False, "dry_run": dry_run, "valid_rows": len(planned), "errors": errors[:200],
                "error_count": len(errors), "unknown_skus": unknown[:50], "unknown_count": len(unknown)}
    for p, ch in planned:
        param_changes = {k: v for k, v in ch.items() if FIELDS[k][0]}
        for k, v in param_changes.items():
            setattr(p, FIELDS[k][0], v)
        if param_changes:
            p.params_assumed = False
        if "on_hand" in ch or "backorders" in ch:
            prev = latest_inventory(db, org.id, p.id)
            db.add(InventoryRecord(
                organization_id=org.id, product_id=p.id,
                as_of=as_of or (prev.as_of if prev else date.today()),
                on_hand=ch.get("on_hand", prev.on_hand if prev else 0.0),
                backorders=ch.get("backorders", prev.backorders if prev else 0.0), is_assumed=False))
    db.commit()
    return {"applied": True, "dry_run": False, "updated": len(planned), "errors": [], "error_count": 0,
            "unknown_skus": unknown[:50], "unknown_count": len(unknown)}
