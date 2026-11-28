# Experiments and Results

All numbers below come from `research/experiments/benchmark_uci_top50_v3.json` (run 2026-11-28, 726 s, seed 42, dataset version `c4667361856f7567`). The notebook `research/notebooks/reproduce_findings.ipynb` and the app's *Research & Evidence* page read the same file.

## Reproduce

```bash
python scripts/prepare_uci.py                                   # processed UCI series
python scripts/run_benchmark.py --products 50 --id my_run       # ~12 min on a laptop
python scripts/run_benchmark.py --quick                         # ~15 s smoke run (10 products, fast models)
```

**Reproducibility checks performed.** v1, v2 and v3 produce identical forecasting tables, and the policy variants they share are identical (e.g. static normal-SS policy 63,698.82; forecast-driven[SES] normal-SS 32,254.83). Determinism holds given the seed and dataset version. The notebook re-derives the paired tests from per-product rows and re-simulates a product from scratch, and both match the stored values exactly.

## Design

| Item | Setting |
|---|---|
| Data | UCI Online Retail, top 50 SKUs by cleaned units (17 erratic, 33 lumpy), 374 daily observations each |
| Forecast evaluation | expanding window, 4 folds × 28 days ending 2011-12-09, identical folds for all 7 models |
| Simulation split | train 2010-12-01 + 187 days; evaluate the remaining 187 days (≈ Jun–Dec 2011, contains the Q4 ramp) |
| Costs (assumed) | unit cost 0.6 × price; H = 25 %/yr of cost; p = 0.4 × price; S = £25; L = 7 d, σL = 2 d; 95 % CSL target; lost sales |
| Safety stock | **empirical** (block bootstrap + lead-time sampling + review undershoot, default) and **normal** (`|normal` rows) |
| Fairness | identical demand, starting stock μ(L+14), lead-time draws and costs for every policy |
| Statistics | per-product paired Wilcoxon signed-rank tests on total cost (totals are dominated by a few high-volume SKUs) |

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

SKU-level daily demand is close to unforecastable here (WAPE ≈ 100 %). No model beat naive on pooled WAPE; SES and Croston have the lowest median MASE and far less bias. The ML models were the least accurate and over-forecast strongly.

## 2. The main result: safety stock method

| Policy | Safety stock | Mean CSL (target 95 %) | Fill rate | Stockout days / SKU | Total cost (£) |
|---|---|---:|---:|---:|---:|
| Static EOQ + ROP | normal | 75.8 % | 88.0 % | 6.8 | 63,699 |
| Static EOQ + ROP | **empirical** | **90.5 %** | **92.9 %** | **3.1** | **50,034 (−21.5 %)** |
| Re-estimated EOQ + ROP | normal | 86.1 % | 94.0 % | 3.3 | 38,716 |
| Re-estimated EOQ + ROP | **empirical** | **91.6 %** | **96.9 %** | **2.1** | **27,818 (−28.1 %)** |
| Forecast-driven (SES) | normal | 83.9 % | 95.7 % | 2.9 | 32,255 |
| Forecast-driven (SES) | **empirical** | **90.8 %** | **96.3 %** | **2.0** | **30,324 (−6.0 %)** |
| Forecast-driven (GB) | empirical | 91.7 % | 97.1 % | 1.7 | 28,983 |
| Baseline (replenish sales) | – | 76.8 % | 84.9 % | 13.6 | 69,223 |

Per-SKU paired tests (empirical − normal): static −8.3 % median, cheaper on 29/50, **p = 0.008**; re-estimated +2.4 % (p = 0.36, n.s.); forecast-driven +4.4 % (p = 0.33, n.s.).

**Why it works.** The normal formula $z\sigma\sqrt L$ assumes symmetric, light-tailed lead-time demand and ignores that, with daily review, the inventory position is already *below* the reorder point when an order is triggered. UCI demand has closed Saturdays and large wholesale orders. The empirical method takes the 95th percentile of *actual* consecutive-day demand (or forecast-error) totals, sampling the lead time from its distribution. It adds the renewal-theory undershoot, $U = V\cdot W$, with $V$ a size-biased daily demand and $W\sim U(0,1)$. It places more protection on lumpy items and less on smooth ones, so totals fall while service rises.

**Diagnosis of the remaining gap to 95 %.** On *stationary* lumpy synthetic demand the empirical static policy achieves 93.5 % (normal: 84.3 %), and on stationary Poisson demand 94.6 %. The remaining shortfall on UCI is therefore mostly the Q4 demand ramp, which no estimate built from the past can anticipate. The undershoot term alone added ~3 points (static policy 90.2 % → 93.5 % on the synthetic lumpy test).

## 3. Policies compared (empirical safety stock)

| Comparison (A − B) | A cheaper on | Median relative Δ | Wilcoxon p |
|---|---:|---:|---:|
| Forecast-driven (SES) − static | 30/50 | −4.0 % | 0.26 (n.s.) |
| Forecast-driven (GB) − static | 31/50 | −3.7 % | 0.26 (n.s.) |
| Forecast-driven (SES) − re-estimated | 24/50 | +0.3 % | 0.26 (n.s.) |
| Re-estimated − static | 28/50 | −3.3 % | 0.28 (n.s.) |
| Static − baseline | 47/50 | −60.9 % | 1.4 × 10⁻¹⁰ |
| Forecast-driven (SES) − baseline | 48/50 | −63.4 % | 8.9 × 10⁻¹⁵ |

With normal safety stock (v2), forecast-driven beat static on 34/50 SKUs (median −8.9 %, p = 0.0065). Once safety stock is distribution-free, that per-SKU advantage is no longer significant. Much of what looked like "forecasting value" was the dynamic policy partly compensating for a mis-specified safety stock. In aggregate, the adaptive policies still cost about 40 % less than static (27.8–30.3 k vs 50.0 k). That gap comes from a minority of high-volume SKUs whose demand ramped up in Q4.

## 4. Service level vs cost (25 SKUs, empirical safety stock)

| Target CSL | Static: cost · fill | Re-estimated: cost · fill | Forecast-driven: cost · fill |
|---|---|---|---|
| 80 % | 53,113 · 84.9 % | 32,660 · 91.4 % | 24,781 · 93.7 % |
| 90 % | 47,802 · 87.9 % | 22,412 · 94.9 % | 23,578 · 94.6 % |
| 95 % | 40,410 · 90.5 % | 19,499 · 96.3 % | 21,808 · 95.2 % |
| 97.5 % | 37,786 · 91.5 % | 19,185 · 96.9 % | 19,954 · 96.7 % |
| 99 % | 33,421 · 93.2 % | 19,289 · 96.7 % | 19,802 · 96.9 % |

With a shortage penalty of 40 % of price, total cost keeps falling up to ~97.5 % for the adaptive policies and then flattens. Raising the target buys stock: forecast-driven average stock value goes from £35.8 k at 80 % to £53.4 k at 99 %.

## 5. Robustness (synthetic, 10 seeds; empirical safety stock; cost · CSL)

| Scenario | Static | Re-estimated | Forecast-driven | Best |
|---|---|---|---|---|
| Stable | 628 · 94.6 % | 625 · 91.5 % | 624 · 93.1 % | tie (≤ 0.6 %) |
| Seasonal | 660 · 94.6 % | 680 · 80.8 % | **658** · 90.9 % | FD ≈ static |
| Trending | 2,618 · 10.0 % | 793 · 75.6 % | **777** · 86.9 % | **adaptive (−70 %)** |
| Intermittent | 180 · 92.0 % | **178** · 98.0 % | 186 · 100 % | re-estimated |
| Spikes | **727** · 90.4 % | 789 · 90.0 % | 817 · 88.2 % | **static** (FD +12 %) |
| Regime shift | 2,649 · 28.9 % | **852** · 84.7 % | 885 · 87.9 % | **adaptive (−67 %)** |
| Stable, L = 14 d | 665 · 96.9 % | **644** · 92.3 % | 690 · 87.6 % | re-estimated |
| Stable, σL = 4 d | 760 · 94.6 % | **738** · 99.2 % | 745 · 96.9 % | re-estimated |
| Seasonal, L = 21 ± 5 d | **996** · 96.9 % | 1,243 · 89.2 % | 1,254 · 92.6 % | **static (FD +26 %)** |

**Where the forecast-driven policy fails**: spiky demand (+12 %), and long, uncertain lead times combined with seasonality (+26 %). With long lead times, weekly re-estimation chases noise that a long-window static estimate averages out. **Where it is essential**: trends and regime shifts, where static policies collapse (CSL 10–29 %).

**Practical rule from the evidence.** Use a calibrated static policy for stable or spiky items, and adaptive re-estimation for trending or shifting items. The Optimization Lab runs this comparison on each product's own history and recommends the cheaper policy.

## 6. Forecast accuracy vs inventory benefit

Spearman ρ between a SKU's SES WAPE and the relative cost change of forecast-driven vs static: ρ = 0.27 (p = 0.058, n = 50). It is weak and not significant at 5 %. Better point forecasts did not reliably translate into lower inventory cost.

## Experiment log

| ID | Products | Notes |
|---|---:|---|
| `benchmark_uci_top50_v1` | 50 | first full run; normal safety stock; 3 policies + 2 forecasters |
| `benchmark_uci_top50_v2` | 50 | adds the re-estimation ablation; reproduces v1 exactly |
| `benchmark_uci_top50_v3` | 50 | adds distribution-free safety stock (default) vs normal; reproduces the shared v2 results exactly |
