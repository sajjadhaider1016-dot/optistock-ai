"""Transaction data ingestion, validation, cleaning and daily aggregation.

Design rule: *no record is silently removed*. Every row receives a
``flag`` (``ok`` or a reason). Only ``ok`` rows contribute to demand; the
counts for every other flag are reported in the data-quality report.

Cleaning decisions (also in docs/DATASET.md):
  missing_sku / missing_date / missing_quantity → excluded (cannot attribute demand)
  invalid_date                                  → excluded
  duplicate                                     → exact duplicate rows after the first are excluded
  cancellation   (invoice starts with "C")      → excluded from gross demand, counted separately
  negative_quantity (not a cancellation)        → excluded (stock adjustments / damages in UCI data)
  invalid_price  (price ≤ 0 or missing)         → excluded (free samples / adjustments)
  non_product    (postage, fees, manual lines)  → excluded (service codes, not stocked goods)
Demand definition: gross daily units sold per SKU from ``ok`` rows, with all
calendar days between first and last date filled with 0.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

CANONICAL = ["invoice", "sku", "description", "quantity", "date", "price", "customer", "country"]
REQUIRED = ["sku", "quantity", "date"]
SYNONYMS = {
    "invoice": ["invoiceno", "invoice", "invoice_id", "order_id", "orderid", "order", "transaction_id", "receipt"],
    "sku": ["stockcode", "sku", "product_id", "productid", "item_id", "itemcode", "product", "item", "code"],
    "description": ["description", "product_name", "name", "item_name", "title"],
    "quantity": ["quantity", "qty", "units", "units_sold", "amount_units", "sales_qty"],
    "date": ["invoicedate", "date", "order_date", "transaction_date", "timestamp", "datetime", "day"],
    "price": ["unitprice", "price", "unit_price", "unit_cost", "selling_price"],
    "customer": ["customerid", "customer_id", "customer", "client_id"],
    "country": ["country", "region", "market"],
}
NON_PRODUCT_CODES = {"POST", "DOT", "M", "D", "C2", "BANK CHARGES", "AMAZONFEE", "CRUK", "PADS",
                     "S", "B", "ADJUST", "ADJUST2", "TEST001", "TEST002", "GIFT_0001_10"}
MAX_ROWS = 2_000_000
ALLOWED_EXT = {".csv", ".xlsx"}


class DataValidationError(ValueError):
    pass


def _norm(col: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(col).strip().lower().replace(" ", "_"))


def detect_columns(columns: list[str]) -> dict[str, str | None]:
    """Map canonical names → source column using a synonym list."""
    normed = {_norm(c): c for c in columns}
    mapping: dict[str, str | None] = {}
    for canon, syns in SYNONYMS.items():
        mapping[canon] = next((normed[s] for s in syns if s in normed), None)
    return mapping


def read_table(content: bytes, filename: str) -> pd.DataFrame:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXT:
        raise DataValidationError(f"Unsupported file type '{ext}'. Allowed: CSV, XLSX.")
    # check the content, not just the name (a renamed executable or archive is refused)
    if ext == ".xlsx" and not content.startswith(b"PK\x03\x04"):
        raise DataValidationError("This is not a valid Excel (.xlsx) file.")
    if ext == ".csv" and b"\x00" in content[:8192]:
        raise DataValidationError("This is not a text CSV file.")
    try:
        if ext == ".csv":
            for enc in ("utf-8", "latin-1"):
                try:
                    df = pd.read_csv(io.BytesIO(content), encoding=enc, dtype=str,
                                     nrows=MAX_ROWS + 1, on_bad_lines="warn")
                    break
                except UnicodeDecodeError:
                    continue
        else:
            df = pd.read_excel(io.BytesIO(content), dtype=str, engine="openpyxl", nrows=MAX_ROWS + 1)
    except DataValidationError:
        raise
    except Exception as exc:  # parser errors → user-facing validation error
        raise DataValidationError(f"Could not parse file: {type(exc).__name__}: {exc}") from exc
    if len(df) > MAX_ROWS:
        raise DataValidationError(f"File has more than {MAX_ROWS:,} rows.")
    if df.empty:
        raise DataValidationError("File contains no rows.")
    return df


def _parse_dates(s: pd.Series, dayfirst: bool | None) -> pd.Series:
    if dayfirst is None:
        a = pd.to_datetime(s, errors="coerce", dayfirst=False, format="mixed")
        b = pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed")
        return b if b.notna().sum() > a.notna().sum() else a
    return pd.to_datetime(s, errors="coerce", dayfirst=dayfirst, format="mixed")


@dataclass
class CleanResult:
    rows: pd.DataFrame          # all rows with canonical columns + flag
    daily: pd.DataFrame         # sku, date, quantity, revenue (complete calendar)
    products: pd.DataFrame      # sku, description, unit_price, stats, demand_class
    report: dict


def clean_transactions(raw: pd.DataFrame, mapping: dict[str, str | None] | None = None,
                       dayfirst: bool | None = None) -> CleanResult:
    mapping = mapping or detect_columns(list(raw.columns))
    missing_req = [c for c in REQUIRED if not mapping.get(c) or mapping[c] not in raw.columns]
    if missing_req:
        raise DataValidationError(f"Required columns not mapped: {missing_req}. "
                                  f"Available: {list(raw.columns)}")
    df = pd.DataFrame({canon: raw[src] if src in raw.columns else pd.Series([None] * len(raw))
                       for canon, src in mapping.items() if src})
    for c in CANONICAL:
        if c not in df:
            df[c] = None
    df["sku"] = df["sku"].astype("string").str.strip()
    df["invoice"] = df["invoice"].astype("string").str.strip()
    df["quantity_num"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["price_num"] = pd.to_numeric(df["price"], errors="coerce")
    df["date_parsed"] = _parse_dates(df["date"], dayfirst)
    has_price = mapping.get("price") is not None

    flag = pd.Series("ok", index=df.index, dtype="object")

    def mark(cond: pd.Series, reason: str) -> None:
        sel = cond.fillna(False) & (flag == "ok")
        flag[sel] = reason

    mark(df["sku"].isna() | (df["sku"] == ""), "missing_sku")
    mark(df["date"].isna(), "missing_date")
    mark(df["date_parsed"].isna(), "invalid_date")
    mark(df["quantity_num"].isna(), "missing_quantity")
    dup = df.duplicated(subset=[c for c in CANONICAL if mapping.get(c)], keep="first")
    mark(dup, "duplicate")
    is_cancel = df["invoice"].fillna("").str.upper().str.startswith("C")
    mark(is_cancel, "cancellation")
    mark(df["quantity_num"] < 0, "negative_quantity")
    mark(df["quantity_num"] == 0, "zero_quantity")
    if has_price:
        mark(df["price_num"].isna() | (df["price_num"] <= 0), "invalid_price")
    mark(df["sku"].str.upper().isin(NON_PRODUCT_CODES), "non_product")
    _flag_reversed_sales(df, flag, is_cancel)
    df["flag"] = flag

    ok = df[df["flag"] == "ok"].copy()
    ok["day"] = ok["date_parsed"].dt.normalize()
    ok["revenue"] = ok["quantity_num"] * ok["price_num"].fillna(0)
    report = {
        "rows_total": int(len(df)),
        "rows_used": int(len(ok)),
        "flag_counts": {k: int(v) for k, v in df["flag"].value_counts().items()},
        "column_mapping": mapping,
        "missing_values": {c: int(df[c].isna().sum()) for c in CANONICAL if mapping.get(c)},
        "cancelled_units": float(-df.loc[df["flag"] == "cancellation", "quantity_num"].sum()),
        "date_range": None,
        "products": 0,
        "decisions": __doc__.split("Cleaning decisions")[1].strip() if __doc__ else "",
    }
    if ok.empty:
        report["warnings"] = ["No valid rows remain after validation."]
        empty = pd.DataFrame(columns=["sku", "date", "quantity", "revenue"])
        return CleanResult(df, empty, pd.DataFrame(), report)

    agg = ok.groupby(["sku", "day"], as_index=False).agg(quantity=("quantity_num", "sum"),
                                                         revenue=("revenue", "sum"))
    start, end = agg["day"].min(), agg["day"].max()
    calendar = pd.date_range(start, end, freq="D")
    report["date_range"] = {"start": start.date().isoformat(), "end": end.date().isoformat(),
                            "days": int(len(calendar))}
    agg["sku"] = agg["sku"].astype(str)
    qty = agg.pivot(index="day", columns="sku", values="quantity").reindex(calendar).fillna(0.0)
    rev = agg.pivot(index="day", columns="sku", values="revenue").reindex(calendar).fillna(0.0)
    qty.index.name = rev.index.name = "date"
    daily = (qty.stack().rename("quantity").to_frame()
             .join(rev.stack().rename("revenue")).reset_index())
    daily = daily[["sku", "date", "quantity", "revenue"]].sort_values(["sku", "date"],
                                                                      ignore_index=True)
    days_with_any_sale = agg["day"].nunique()
    report["calendar_days_without_any_sales"] = int(len(calendar) - days_with_any_sale)

    desc = (ok.dropna(subset=["description"]).groupby("sku")["description"]
            .agg(lambda x: x.mode().iat[0] if not x.mode().empty else None))
    price = ok.groupby("sku")["price_num"].median()
    stats = daily.groupby("sku")["quantity"].agg(total="sum", mean="mean", std="std",
                                                 zero_share=lambda x: float((x == 0).mean()))
    cls = daily.groupby("sku")["quantity"].apply(lambda x: classify_demand(x.to_numpy()))
    products = stats.join(desc.rename("description")).join(price.rename("unit_price")) \
        .join(cls.rename("demand_class")).reset_index().sort_values("total", ascending=False)
    report["products"] = int(len(products))
    report["demand_classes"] = {k: int(v) for k, v in products["demand_class"].value_counts().items()}
    report["warnings"] = []
    if report["calendar_days_without_any_sales"] > 0.1 * len(calendar):
        report["warnings"].append(
            f"{report['calendar_days_without_any_sales']} calendar days have no sales for any "
            "product (e.g. closed days). They are kept as zero-demand days.")
    return CleanResult(df, daily, products, report)


def _flag_reversed_sales(df: pd.DataFrame, flag: pd.Series, is_cancel: pd.Series) -> None:
    """Flag sales that are exactly reversed by a later cancellation line
    (same SKU, same customer, same absolute quantity, sale dated on/before the
    cancellation). One cancellation reverses at most one sale (the most
    recent matching one). Without this, e.g. UCI SKU 23843 would show an
    80,995-unit sale that the customer cancelled the same day."""
    cust = df["customer"].astype("string").fillna("")
    key = df["sku"].fillna("") + "|" + cust + "|" + df["quantity_num"].abs().astype("string")
    canc = df[is_cancel.fillna(False) & (df["quantity_num"] < 0) & (cust != "")]
    if canc.empty:
        return
    n_cancel = canc.groupby(key[canc.index]).size()
    last_cancel = canc.groupby(key[canc.index])["date_parsed"].max()
    sales_idx = df.index[(flag == "ok") & key.isin(n_cancel.index)]
    if len(sales_idx) == 0:
        return
    s = pd.DataFrame({"key": key[sales_idx], "date": df.loc[sales_idx, "date_parsed"]})
    s = s[s["date"] <= s["key"].map(last_cancel)]
    s = s.sort_values("date", ascending=False)
    s["rank"] = s.groupby("key").cumcount()
    rev = s[s["rank"] < s["key"].map(n_cancel)].index
    flag[rev] = "reversed_by_cancellation"


def classify_demand(y: np.ndarray) -> str:
    """Syntetos–Boylan–Croston classification using ADI (average inter-demand
    interval) and CV² of non-zero demand sizes; cut-offs 1.32 and 0.49."""
    nz = y[y > 0]
    if len(nz) == 0:
        return "no_demand"
    adi = len(y) / len(nz)
    cv2 = float((np.std(nz) / np.mean(nz)) ** 2) if len(nz) > 1 else 0.0
    if adi < 1.32:
        return "smooth" if cv2 < 0.49 else "erratic"
    return "intermittent" if cv2 < 0.49 else "lumpy"


def preview(df: pd.DataFrame, n: int = 20) -> list[dict]:
    h = df.head(n).astype(object)
    return h.where(pd.notna(h), None).astype(str).where(pd.notna(h), None).to_dict("records")
