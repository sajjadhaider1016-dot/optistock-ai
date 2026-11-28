"""Download (optional) and preprocess the UCI Online Retail dataset.

Source: Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning
Repository. https://doi.org/10.24432/C5BW33 — licensed CC BY 4.0.

Usage:
    python scripts/prepare_uci.py            # uses datasets/raw/Online Retail.xlsx, downloads if missing
    python scripts/prepare_uci.py --top 100

Outputs (datasets/processed/):
    uci_online_retail_top100_daily.csv     sku,date,quantity,revenue (complete calendar)
    uci_online_retail_top100_products.csv  per-SKU stats and demand class
    uci_online_retail_quality_report.json  full data-quality report for ALL rows
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pandas as pd  # noqa: E402

from app.data.pipeline import clean_transactions  # noqa: E402

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
RAW = ROOT / "datasets" / "raw" / "Online Retail.xlsx"
OUT = ROOT / "datasets" / "processed"


def ensure_raw() -> Path:
    if RAW.exists():
        return RAW
    print(f"Downloading {URL} ...")
    RAW.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=600) as r:  # noqa: S310 (fixed https URL)
        data = r.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
        RAW.write_bytes(z.read(member))
    return RAW


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=100)
    args = ap.parse_args()
    path = ensure_raw()
    print(f"Reading {path} (this takes ~1–2 minutes) ...")
    raw = pd.read_excel(path, dtype=str, engine="openpyxl")
    print(f"{len(raw):,} rows; cleaning ...")
    res = clean_transactions(raw, dayfirst=False)
    OUT.mkdir(parents=True, exist_ok=True)
    top = res.products.head(args.top)
    daily = res.daily[res.daily["sku"].isin(set(top["sku"]))].copy()
    daily["date"] = pd.to_datetime(daily["date"]).dt.date
    daily.to_csv(OUT / f"uci_online_retail_top{args.top}_daily.csv", index=False)
    top.to_csv(OUT / f"uci_online_retail_top{args.top}_products.csv", index=False)
    report = {**res.report, "source": URL, "doi": "10.24432/C5BW33", "license": "CC BY 4.0",
              "top_n_exported": args.top,
              "all_products_demand_classes": res.report.get("demand_classes"),
              "exported_products_demand_classes": {k: int(v) for k, v in top["demand_class"].value_counts().items()}}
    (OUT / "uci_online_retail_quality_report.json").write_text(json.dumps(report, indent=2, default=str),
                                                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("rows_total", "rows_used", "flag_counts", "date_range",
                                             "products")}, indent=2, default=str))


if __name__ == "__main__":
    main()
