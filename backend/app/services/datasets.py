"""Dataset import service: cleaned daily demand → database rows.

Operational parameters that the source data does not contain (unit cost,
ordering/holding/shortage cost, lead time, on-hand stock) are filled with
DOCUMENTED ASSUMPTIONS and flagged ``params_assumed`` / ``is_assumed`` so
the UI can label them. Users can edit every one of them.
"""

from __future__ import annotations

import hashlib
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..data.pipeline import classify_demand, clean_transactions
from ..models import Dataset, InventoryRecord, Organization, Product, SalesTransaction, Supplier

# Currencies a dataset can be recorded in, and the assumed fixed cost of placing
# one purchase order in each (overridable per product).
CURRENCIES = {"PKR": 2000.0, "GBP": 25.0, "USD": 30.0, "EUR": 30.0, "INR": 1500.0,
              "AED": 100.0, "SAR": 100.0}

ASSUMPTIONS = {
    "unit_cost": "60% of median observed selling price (gross margin assumption 40%)",
    "shortage_cost": "lost gross margin per unit = selling price − unit cost",
    "holding_rate_annual": "25% of unit cost per year (capital, storage, obsolescence)",
    "ordering_cost": "a fixed cost per purchase order (GBP 25, PKR 2,000, ...)",
    "lead_time": "7 days mean, 2 days standard deviation (assumed supplier)",
    "on_hand": "seeded draw of 5–40 days of mean demand (no inventory positions in source data)",
    "unit_volume": "0.002 m³ per unit",
}
DEFAULT_MAX_PRODUCTS = 100
UCI_SAMPLE = "processed/uci_online_retail_top100_daily.csv"
UCI_PRODUCTS = "processed/uci_online_retail_top100_products.csv"
UCI_REPORT = "processed/uci_online_retail_quality_report.json"


def content_hash(df: pd.DataFrame) -> str:
    h = hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes())
    return h.hexdigest()[:16]


def import_daily(db: Session, org: Organization, daily: pd.DataFrame, products: pd.DataFrame,
                 report: dict, name: str, source: str, source_detail: str = "",
                 filename: str | None = None, mapping: dict | None = None,
                 max_products: int = DEFAULT_MAX_PRODUCTS, seed: int = 11,
                 currency: str = "GBP") -> Dataset:
    """daily: sku,date,quantity,revenue ; products: sku,description,unit_price,...
    ``currency`` is the currency the prices are recorded in (labels only, no conversion)."""
    if currency not in CURRENCIES:
        raise ValueError(f"Unsupported currency {currency!r}. Use one of {sorted(CURRENCIES)}.")
    order_cost = CURRENCIES[currency]
    products = products.sort_values("total", ascending=False).head(max_products)
    keep = set(products["sku"])
    daily = daily[daily["sku"].isin(keep)].copy()
    daily["date"] = pd.to_datetime(daily["date"]).dt.date
    report = {**report, "products_imported": int(len(products)),
              "product_limit": max_products, "currency": currency,
              "assumptions": {**ASSUMPTIONS, "ordering_cost": f"{currency} {order_cost:,.0f} per purchase order"}}
    ds = Dataset(organization_id=org.id, name=name, source=source, source_detail=source_detail,
                 filename=filename, quality_report=report, column_mapping=mapping or {},
                 start_date=min(daily["date"]) if len(daily) else None,
                 end_date=max(daily["date"]) if len(daily) else None,
                 n_products=len(products), version=content_hash(daily[["sku", "date", "quantity"]]),
                 currency=currency)
    db.add(ds)
    db.flush()
    sup = Supplier(organization_id=org.id, name="Assumed supplier (7 ± 2 days)",
                   lead_time_days=7, lead_time_std_days=2, is_assumed=True)
    db.add(sup)
    db.flush()
    rng = np.random.default_rng(seed)
    sku_to_id: dict[str, int] = {}
    as_of = ds.end_date or date.today()
    for _, r in products.iterrows():
        price = float(r.get("unit_price") or 0) or 2.0
        cost = round(0.6 * price, 4)
        g = daily.loc[daily["sku"] == r["sku"], "quantity"].to_numpy(float)
        p = Product(organization_id=org.id, dataset_id=ds.id, supplier_id=sup.id, sku=str(r["sku"]),
                    description=str(r.get("description") or "")[:300], unit_cost=cost,
                    ordering_cost=order_cost, holding_rate_annual=0.25,
                    shortage_cost=round(price - cost, 4), lead_time_days=7, lead_time_std_days=2,
                    moq=0, pack_size=1, unit_volume=0.002, service_level=0.95,
                    demand_class=classify_demand(g), total_units=float(g.sum()),
                    mean_daily=float(g.mean()) if len(g) else 0.0,
                    std_daily=float(g.std(ddof=1)) if len(g) > 1 else 0.0,
                    zero_share=float((g == 0).mean()) if len(g) else 1.0, params_assumed=True)
        db.add(p)
        db.flush()
        sku_to_id[p.sku] = p.id
        db.add(InventoryRecord(organization_id=org.id, product_id=p.id, as_of=as_of,
                               on_hand=float(round(p.mean_daily * rng.uniform(5, 40))),
                               backorders=0, is_assumed=True))
    rows = [{"organization_id": org.id, "product_id": sku_to_id[s], "date": d,
             "quantity": float(q), "revenue": float(rv)}
            for s, d, q, rv in daily[["sku", "date", "quantity", "revenue"]].itertuples(index=False)]
    db.execute(SalesTransaction.__table__.insert(), rows)
    org.active_dataset_id = ds.id
    db.commit()
    return ds


def import_transactions(db: Session, org: Organization, raw: pd.DataFrame, name: str,
                        filename: str, mapping: dict | None = None,
                        max_products: int = DEFAULT_MAX_PRODUCTS, currency: str | None = None) -> Dataset:
    res = clean_transactions(raw, mapping)
    if res.daily.empty:
        from ..data.pipeline import DataValidationError
        raise DataValidationError("No valid sales rows after cleaning: " +
                                  str(res.report.get("flag_counts")))
    return import_daily(db, org, res.daily, res.products, res.report, name=name, source="upload",
                        source_detail=f"User upload: {filename}", filename=filename,
                        mapping=res.report["column_mapping"], max_products=max_products,
                        currency=currency or org.currency or "PKR")


def load_uci_sample(db: Session, org: Organization, max_products: int = 60) -> Dataset:
    import json
    base = get_settings().datasets_dir
    daily = pd.read_csv(base / UCI_SAMPLE, parse_dates=["date"])
    products = pd.read_csv(base / UCI_PRODUCTS)
    report = json.loads((base / UCI_REPORT).read_text(encoding="utf-8"))
    return import_daily(db, org, daily, products, report,
                        name="UCI Online Retail (top products, daily)", source="public_uci",
                        source_detail=("Chen, D. (2015). Online Retail [Dataset]. UCI Machine "
                                       "Learning Repository. https://doi.org/10.24432/C5BW33 "
                                       "(CC BY 4.0). Real transactions 2010-12-01 to 2011-12-09."),
                        max_products=max_products, currency="GBP")


def load_synthetic_sample(db: Session, org: Organization) -> Dataset:
    from ..data.synthetic import synthetic_transactions
    raw = synthetic_transactions()
    res = clean_transactions(raw)
    return import_daily(db, org, res.daily, res.products, res.report,
                        name="Synthetic demo dataset (6 demand scenarios)", source="synthetic",
                        source_detail="Generated by app.data.synthetic (seed 7). NOT real data.",
                        currency=org.currency if org.currency in CURRENCIES else "GBP")


def delete_dataset(db: Session, org: Organization, dataset_id: int) -> None:
    ds = db.scalar(select(Dataset).where(Dataset.id == dataset_id,
                                         Dataset.organization_id == org.id))
    if ds is None:
        raise LookupError("Dataset not found")
    pids = select(Product.id).where(Product.dataset_id == ds.id)
    db.execute(delete(SalesTransaction).where(SalesTransaction.product_id.in_(pids)))
    db.delete(ds)
    if org.active_dataset_id == dataset_id:
        org.active_dataset_id = None
    db.commit()
