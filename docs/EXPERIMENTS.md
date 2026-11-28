# Experiments and Results

All numbers below are copied from `research/experiments/benchmark_uci_top50_v2.json` (run 2026-11-28, 896 s, seed 42, dataset version `c4667361856f7567`). The notebook `research/notebooks/reproduce_findings.ipynb` and the app's *Research & Evidence* page read the same file.

## Reproduce

```bash
python scripts/prepare_uci.py                                   # processed UCI series
python scripts/run_benchmark.py --products 50 --id my_run       # ~15 min on a laptop
python scripts/run_benchmark.py --quick                         # ~10 s smoke version (10 products, fast models)
```

**Reproducibility check performed.** The v1 run (without the ablation policy) and the v2 run produced *identical* forecasting tables and identical totals for every policy they share (e.g. traditional 63,698.82; forecast-driven[SES] 32,254.83), confirming determinism given the seed and dataset version.

## Design

| Item | Setting |
|---|---|
| Data | UCI Online Retail, top 50 SKUs by cleaned units (17 erratic, 33 lumpy), 374 daily observations each |
| Forecast evaluation | expanding window, 4 folds × 28 days ending 2011-12-09, identical folds for all 7 models |
| Simulation split | train 2010-12-01 + 187 days; evaluate the remaining 187 days (≈ Jun–Dec 2011) |
| Costs (assumed) | unit cost 0.6 × price; H = 25 %/yr of cost; p = 0.4 × price; S = £25; L = 7 d, σL = 2 d; 95 % CSL; lost sales |
| Fairness | identical demand, starting stock μ(L+14), lead-time draws and costs for every policy |
| Statistics | per-product paired Wilcoxon signed-rank test on total cost (totals are dominated by a few high-volume SKUs) |

## 1. Forecasting accuracy (28-day horizon)

| Model | MAE (mean) | RMSE (mean) | WAPE (pooled) | Bias (pooled) | MASE (median) | Best on |
|---|---:|---:|---:|---:|---:|---:|
| Naive | 67.0 | 137.3 | 96.9 % | −26.7 % | 1.079 | 20 |
| Croston (SBA) | 67.6 | 129.4 | 97.8 % | −8.3 % | 0.968 | 4 |
| SES | 68.4 | 129.6 | 99.0 % | −4.1 % | 0.949 | 4 |
| Moving average (28 d) | 68.5 | 129.4 | 99.1 % | −7.0 % | 0.982 | 6 |
| Seasonal naive (7 d) | 73.9 | 160.1 | 106.9 % | −9.4 % | 1.100 | 9 |
| Gradient boosting | 77.4 | 139.3 | 112.0 % | +14.7 % | 1.152 | 3 |
| Random forest | 82.2 | 139.3 | 119.0 % | +32.4 % | 1.087 | 4 |

* WAPE near 100 % shows these SKU-level daily series are hard to forecast (lumpy wholesale orders, closed days).
* No model beat naive on pooled WAPE; SES/Croston have the lowest median MASE and far smaller bias than naive.
* **The ML models were the least accurate** and strongly over-forecast — with ~300 training days, tree ensembles overfit noise.
* By class: on *erratic* items moving average/Croston/SES are best (WAPE 0.88–0.89); on *lumpy* items naive is best (0.99) and RF is worst (1.33).

## 2. Inventory policies (historical simulation, real demand)

| Policy | Total cost | Ordering | Holding | Shortage | Fill rate | Mean CSL | Stockout days / SKU |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline (replenish sales) | 69,223 | 16,175 | 4,805 | 48,243 | 84.9 % | 76.8 % | 13.6 |
| Traditional static EOQ + ROP | 63,699 | 8,275 | 6,772 | 48,652 | 88.0 % | 75.8 % | 6.8 |
| Ablation: re-estimated EOQ + ROP | 38,716 | 7,300 | 7,796 | 23,620 | 94.0 % | 86.1 % | 3.3 |
| Forecast-driven (SES) | 32,255 | 7,150 | 7,905 | 17,200 | 95.7 % | 83.9 % | 2.9 |
| Forecast-driven (gradient boosting) | 32,282 | 6,625 | 9,586 | 16,071 | 96.1 % | 88.7 % | 2.5 |

(£, summed over 50 SKUs and 187 days; simulated under assumed costs.)

### Paired tests (per-SKU total cost, A − B)

| Comparison | A cheaper on | Median Δ | Median relative Δ | Wilcoxon p |
|---|---:|---:|---:|---:|
| Forecast-driven (SES) − traditional | 34/50 | −32.5 | −8.9 % | 0.0065 |
| Forecast-driven (GB) − traditional | 29/50 | −15.2 | −5.0 % | 0.047 |
| **Forecast-driven (SES) − re-estimated ablation** | **24/50** | **+1.1** | **+0.6 %** | **0.81 (n.s.)** |
| Re-estimated ablation − traditional | 35/50 | −42.8 | −12.4 % | 0.00055 |
| Traditional − baseline | 42/50 | −424.5 | −56.1 % | 8.9 × 10⁻⁶ |
| Forecast-driven (SES) − baseline | 48/50 | −510.2 | −64.8 % | 1.3 × 10⁻¹¹ |

### Interpretation (answering the research question)

1. **Against a static textbook policy, the dynamic forecast-driven policy reduced simulated cost on 68 % of SKUs (median −8.9 %, p = 0.0065) while raising fill rate from 88.0 % to 95.7 %.**
2. **But the ablation shows the benefit comes from re-estimating parameters, not from forecasting skill.** Re-computing the classic formulas from a rolling 90-day window every week captures essentially the same gain (no significant difference vs forecast-driven, p = 0.81).
3. Forecast accuracy did not predict inventory benefit: Spearman ρ = −0.02 (p = 0.90) between a SKU's SES WAPE and its relative cost change.
4. The aggregate total favours forecast-driven over the ablation (32.3 k vs 38.7 k), but that is concentrated in a few high-volume lumpy SKUs; the per-SKU median shows no difference. Report the paired test, not the total.
5. The evaluation half-year contains the Q4 ramp-up absent from the training half, which structurally penalises any static policy. The magnitude of "static vs dynamic" gains is specific to this split.

### By demand class

| Class (SKUs) | Traditional | Ablation | Forecast-driven (SES) | FD − trad., median |
|---|---:|---:|---:|---:|
| Erratic (17) | 13,278 · 94.0 % | 11,293 · 96.4 % | 12,346 · 96.6 % | −1.4 % |
| Lumpy (33) | 50,421 · 84.2 % | 27,424 · 92.5 % | 19,909 · 95.1 % | −17.5 % |

(total cost · fill rate)

## 3. Service level vs cost (25 SKUs, targets 80–99 %)

| Target CSL | Traditional cost · fill | Ablation cost · fill | Forecast-driven cost · fill |
|---|---|---|---|
| 80 % | 57,082 · 83.1 % | 38,161 · 89.4 % | 31,034 · 91.2 % |
| 90 % | 52,918 · 84.9 % | 32,416 · 91.0 % | 25,485 · 93.3 % |
| 95 % | 50,815 · 85.7 % | 30,656 · 92.3 % | 24,156 · 94.2 % |
| 97.5 % | 49,476 · 86.8 % | 27,513 · 93.5 % | 21,768 · 95.4 % |
| 99 % | 47,844 · 87.9 % | 25,829 · 94.0 % | 22,490 · 95.5 % |

Higher targets raise inventory investment (forecast-driven: £30.5 k → £40.8 k average stock value) and, with these shortage penalties, lower total cost: monotonically for the static and ablation policies, and up to 97.5 % for forecast-driven (21,768), which then rises at 99 % (22,490). **No policy achieved its nominal cycle-service-level target**: at the 95 % target the achieved mean CSL was 75.8–88.7 % (Section 2) — the normal lead-time-demand model under-protects lumpy demand.

## 4. Robustness (synthetic, 10 seeds each, mean total cost · fill rate)

| Scenario | Traditional | Ablation | Forecast-driven | Verdict |
|---|---|---|---|---|
| Stable | 666 · 99.6 % | 678 · 99.5 % | 663 · 99.6 % | tie |
| Seasonal | 812 · 98.7 % | 799 · 98.7 % | **711** · 99.3 % | FD best (−12 %) |
| Trending | 3,453 · 86.9 % | 1,029 · 98.6 % | **937** · 99.0 % | static fails |
| Intermittent | 178 · 99.4 % | **176** · 99.5 % | 181 · 99.7 % | FD slightly worse |
| Spikes | 802 · 98.8 % | **792** · 98.7 % | 815 · 98.7 % | FD worse (+2 %) |
| Regime shift | 2,913 · 87.5 % | 1,202 · 97.3 % | **904** · 98.6 % | FD best |
| Stable, L = 14 d | **678** · 99.7 % | 702 · 99.6 % | 715 · 99.5 % | FD worse (+5 %) |
| Stable, σL = 4 d | 765 · 99.6 % | **729** · 100 % | 739 · 99.9 % | ablation best |
| Seasonal, L = 21 ± 5 d | **1,133** · 98.2 % | 1,262 · 98.5 % | 1,230 · 98.1 % | **FD worse (+8.5 %)** |

**Where the proposed method fails**: stationary demand with long lead times, intermittent and spiky demand, and long/uncertain lead times combined with seasonality. **Where it helps**: trends, regime shifts and seasonality with short lead times.

## 5. Sensitivity (analytic)

Safety stock for μ = 20/day, σ = 8, 95 % CSL grows with √L and is dominated by lead-time uncertainty at long lead times (e.g. L = 28 d: 69.6 units with σL = 0 vs 148.9 with σL = 4). The Optimization Lab's ±25 % tornado shows the same ordering for any product.

## 6. Failure cases (largest cost increase, forecast-driven vs traditional)

The worst SKUs are high-volume *erratic* items where the static policy happened to hold enough stock (fill rate 100 %) — e.g. 85123A *White Hanging Heart T-Light Holder* (+164 % cost, fill 94.1 % vs 100 %), 22423 *Regency Cakestand* (+76 %), 22961 *Jam Making Set* (+57 %). The forecast-driven policy reduced stock after quiet weeks and was caught by large wholesale orders.

## Experiment log

| ID | Date | Products | Notes |
|---|---|---:|---|
| `benchmark_uci_top50_v1` | 2026-11-28 | 50 | first full run; 3 policies + 2 forecasters |
| `benchmark_uci_top50_v2` | 2026-11-28 | 50 | adds `rolling_traditional` ablation; reproduces v1 exactly |
