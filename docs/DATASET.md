# Datasets

OptiStock AI distinguishes five kinds of data, and the UI labels each one:

| Kind | Where it appears | Label |
|---|---|---|
| **Public historical data** | UCI Online Retail sales (demand) | `Public historical data` |
| **Synthetic data** | robustness scenarios, synthetic demo dataset, Optimization Lab "custom demand" | `Synthetic` |
| **Simulated operational assumptions** | unit cost, ordering/holding/shortage cost, lead time, on-hand stock for public data | `assumed defaults` badge, warning banners |
| **User business data** | anything uploaded or edited by a signed-in user | `Your uploaded data` |
| **Experimental findings** | `research/experiments/*.json` | read-only, with seed and dataset version |

## UCI Online Retail

* **Source**: Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33 — https://archive.ics.uci.edu/dataset/352/online+retail
* **Licence**: CC BY 4.0 (redistribution of the derived daily series with attribution is permitted).
* **Content**: 541,909 invoice lines of a UK-based online retailer of gift-ware (many wholesale customers), 2010-12-01 → 2011-12-09.
* **Variables used**: `InvoiceNo`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `UnitPrice`, `CustomerID` (Country is ignored).

### Reproducing the processed files

```bash
python scripts/prepare_uci.py          # downloads the zip if datasets/raw/ is empty
```

The raw Excel file is **not committed** (`datasets/raw/` is git-ignored); the derived files in `datasets/processed/` are.

### Cleaning decisions (no silent removal)

Every row receives a flag; only `ok` rows contribute to demand. Order of checks matters (first matching reason wins).

| Flag | Rule | Rows (actual run) | Rationale |
|---|---|---:|---|
| `ok` | valid sale | 519,735 | used for demand |
| `cancellation` | invoice starts with `C` | 9,251 | returns/cancellations are not new demand; counted separately |
| `duplicate` | exact duplicate of an earlier row | 5,268 | double-recorded lines |
| `reversed_by_cancellation` | sale with an exact later cancellation (same SKU, customer, quantity) | 2,825 | e.g. SKU 23843: an 80,995-unit order cancelled the same day would otherwise dominate demand |
| `non_product` | `POST`, `DOT`, `M`, `BANK CHARGES`, `AMAZONFEE`, … | 2,318 | service/fee lines, not stocked goods |
| `negative_quantity` | negative quantity without `C` invoice | 1,336 | stock adjustments / damages |
| `invalid_price` | price ≤ 0 or missing | 1,176 | free samples, adjustments |

Counts above are from `datasets/processed/uci_online_retail_quality_report.json` (generated, not hand-typed).

**Demand definition**: gross daily units per SKU from `ok` rows, on a complete calendar (2010-12-01 … 2011-12-09, 374 days). **69 calendar days have no sales for any product** (53 Saturdays, the Christmas–New Year break and UK bank holidays such as Easter and 2011-05-02, 2011-05-30, 2011-08-29) — they are kept as zero-demand days, which makes many series *lumpy* under the Syntetos–Boylan classification.

**Demand classes** (ADI cut-off 1.32, CV² cut-off 0.49): all 3,906 products → 3,048 lumpy, 828 intermittent, 30 erratic; top-100 exported → 74 lumpy, 26 erratic.

**Exported subset**: the 100 SKUs with the highest cleaned unit volume (`uci_online_retail_top100_daily.csv`). The app's sample loads the top 60; the benchmark uses the top 50.

### Limitations of the data

* Sales ≠ demand: demand lost to past stockouts is unobservable (censoring).
* No inventory positions, lead times, ordering/holding/shortage costs, or stockout records.
* One year only: annual seasonality is a single cycle; the Q4 peak sits entirely in the second half.
* Wholesale customers create very large, irregular orders (lumpy demand).

### Operational assumptions applied to the public data

| Parameter | Assumption |
|---|---|
| Unit cost | 60% of median selling price (40% gross margin) |
| Shortage cost | lost gross margin = price − cost |
| Holding cost | 25% of unit cost per year |
| Ordering cost | £25 per order |
| Lead time | 7 days, σ = 2 days |
| On-hand stock | seeded draw of 5–40 days of mean demand |
| Unit volume | 0.002 m³ |

All are editable per product in **Inventory Planning**; editing clears the `assumed` flag.

Every dataset records its **currency** (labels only, never converted). The UCI sample is in GBP. A shop's own upload uses the currency chosen at import (PKR by default for new workspaces), and the assumed ordering cost is set in that currency (PKR 2,000, GBP 25, USD/EUR 30, INR 1,500, AED/SAR 100).

## Synthetic data (`backend/app/data/synthetic.py`)

Seeded generators for `stable`, `seasonal`, `trending`, `intermittent`, `spikes`, and `regime_shift` demand. Used for robustness experiments and the offline demo dataset. **Never presented as real business results.**

## Uploading your own data

CSV or XLSX, ≤ 25 MB, ≤ 2,000,000 rows. Required columns: product id, date, quantity (auto-detected from common names; mappable in the UI). Optional: price, invoice, customer, description. Up to 300 products (by volume) are imported per dataset. The same cleaning pipeline and quality report apply.
