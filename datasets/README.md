# datasets/

| Path | Content | Committed |
|---|---|---|
| `raw/Online Retail.xlsx` | original UCI file (downloaded by `scripts/prepare_uci.py`) | no |
| `processed/uci_online_retail_top100_daily.csv` | daily units & revenue for the top 100 SKUs, complete calendar | yes |
| `processed/uci_online_retail_top100_products.csv` | per-SKU totals, mean, std, zero share, median price, demand class | yes |
| `processed/uci_online_retail_quality_report.json` | record-flag counts and cleaning decisions for all 541,909 rows | yes |

Source: Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33 (CC BY 4.0). Full documentation: [../docs/DATASET.md](../docs/DATASET.md).
