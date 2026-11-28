# Mathematical formulation (summary)

Full derivations and assumptions: `docs/MATHEMATICAL_MODEL.md`.

* **EOQ** $Q^*=\sqrt{2DS/H}$ — minimises ordering + holding cost.
* **Safety stock** $SS=z\sqrt{L\sigma^2+\mu^2\sigma_L^2}$, $z=\Phi^{-1}(\alpha)$ — covers demand and lead-time uncertainty.
* **Reorder point** $ROP=\sum_{k=1}^{L}\hat y_{t+k}+SS$ — forecast lead-time demand plus protection; $\sigma$ from out-of-sample forecast errors.
* **Inventory position** $IP=$ on-hand + on-order − backorders; order $nQ^*$ when $IP\le ROP$, then MOQ / pack / budget / capacity.
* **Expected cost** $TC=\frac DQ S + H(\frac Q2+SS) + p\frac DQ\sigma_{LT}G(z)$; **fill rate** $\beta=1-\sigma_{LT}G(z)/Q$ (≠ cycle service level).
* **Multi-product MILP**: minimise piecewise-linear cycle cost + shortage-gap penalty s.t. budget, storage, MOQ, integer packs (HiGHS).
* **Simulation**: daily inventory balance with lead times, lost sales/backorders; identical demand and lead-time draws for all policies.

# Research methodology

1. **Data**: UCI Online Retail (541,909 lines, 2010-12 → 2011-12), cleaned with record-level flags; top 50 SKUs by volume.
2. **Forecast evaluation**: 7 models, expanding-window rolling origin (4 folds × 28 days), identical folds; MAE, RMSE, WAPE, bias, MASE.
3. **Policy evaluation**: train on first 187 days, simulate next 187 days; four policies; costs and lead times assumed and stated.
4. **Ablation**: classic formulas re-estimated weekly on a rolling window — isolates "re-estimation" from "forecasting".
5. **Statistics**: per-product paired Wilcoxon signed-rank tests; Spearman correlation of accuracy vs benefit.
6. **Robustness**: 6 synthetic demand regimes × lead-time variants × 10 seeds.
7. **Sensitivity**: service-level sweep 80–99 %; analytic lead-time/uncertainty sweep; ±25 % tornado in the app.
8. **Reproducibility**: seed 42, dataset hash `c4667361856f7567`, one command; a second run reproduced all shared numbers exactly; a notebook recomputes the tests independently.

# Results summary (benchmark_uci_top50_v2)

| Policy | Total cost (£, simulated) | Fill rate | Stockout days / SKU |
|---|---:|---:|---:|
| Baseline (replenish sales) | 69,223 | 84.9 % | 13.6 |
| Static EOQ + ROP | 63,699 | 88.0 % | 6.8 |
| Re-estimated EOQ + ROP (ablation) | 38,716 | 94.0 % | 3.3 |
| Forecast-driven (SES) | 32,255 | 95.7 % | 2.9 |

* Forecast-driven vs static: cheaper on 34/50 SKUs, median −8.9 %, p = 0.0065.
* Forecast-driven vs ablation: 24/50, median +0.6 %, p = 0.81 → **no evidence that better forecasting adds value beyond re-estimation.**
* Forecasting: no model beat naive on pooled WAPE; ML models were the least accurate.
* Fails on: stationary demand with long lead times, seasonal demand with long uncertain lead times, spiky demand.

# Limitations (short)

Sales ≠ demand (censoring); costs, lead times and stock are assumptions; one year of data with the Q4 peak in the test half; lumpy demand strains normal-based formulas (achieved CSL 76–89 % vs 95 % target). See `docs/LIMITATIONS.md`.
