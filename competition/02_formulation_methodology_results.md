# Mathematical formulation (summary)

Full derivations and assumptions: `docs/MATHEMATICAL_MODEL.md`.

* **EOQ** $Q^*=\sqrt{2DS/H}$ — minimises ordering + holding cost.
* **Safety stock (default, distribution-free)** $SS=Q_\alpha\big(\sum_{t=s}^{s+L_b-1} d_t + V\,W\big)$ by block bootstrap: $L_b$ drawn from the lead-time distribution, $d_t$ = demand deviations or forecast errors, $V W$ = review undershoot (size-biased daily demand × uniform). **Textbook comparison**: $SS=z\sqrt{L\sigma^2+\mu^2\sigma_L^2}$, $z=\Phi^{-1}(\alpha)$.
* **Reorder point** $ROP=\sum_{k=1}^{L}\hat y_{t+k}+SS$ — forecast lead-time demand plus protection; $\sigma$ from out-of-sample forecast errors.
* **Inventory position** $IP=$ on-hand + on-order − backorders; order $nQ^*$ when $IP\le ROP$, then MOQ / pack / budget / capacity.
* **Expected cost** $TC=\frac DQ S + H(\frac Q2+SS) + p\frac DQ\sigma_{LT}G(z)$; **fill rate** $\beta=1-\sigma_{LT}G(z)/Q$ (≠ cycle service level).
* **Multi-product MILP**: minimise piecewise-linear cycle cost + shortage-gap penalty s.t. budget, storage, MOQ, integer packs (HiGHS).
* **Simulation**: daily inventory balance with lead times, lost sales/backorders; identical demand and lead-time draws for all policies.

# Research methodology

1. **Data**: UCI Online Retail (541,909 lines, 2010-12 → 2011-12), cleaned with record-level flags; top 50 SKUs by volume.
2. **Forecast evaluation**: 7 models, expanding-window rolling origin (4 folds × 28 days), identical folds; MAE, RMSE, WAPE, bias, MASE.
3. **Policy evaluation**: train on first 187 days, simulate next 187 days; four policies; costs and lead times assumed and stated.
4. **Ablations**: classic formulas re-estimated weekly on a rolling window (isolates re-estimation from forecasting); every policy run with both normal and empirical safety stock (isolates the safety-stock method).
5. **Statistics**: per-product paired Wilcoxon signed-rank tests; Spearman correlation of accuracy vs benefit.
6. **Robustness**: 6 synthetic demand regimes × lead-time variants × 10 seeds.
7. **Sensitivity**: service-level sweep 80–99 %; analytic lead-time/uncertainty sweep; ±25 % tornado in the app.
8. **Reproducibility**: seed 42, dataset hash `c4667361856f7567`, one command; a second run reproduced all shared numbers exactly; a notebook recomputes the tests independently.

# Results summary (benchmark_uci_top50_v3)

**Contribution 1: distribution-free safety stock.** The textbook formula $z\sigma\sqrt L$ under-protected real lumpy demand: achieved cycle service was only 76–86 % against a 95 % target. Replacing it with a block-bootstrap quantile of actual lead-time demand, with sampled lead times and the renewal-theory review undershoot, gave:

| Policy | CSL normal → empirical | Fill rate | Total cost change |
|---|---|---|---:|
| Static EOQ + ROP | 75.8 % → **90.5 %** | 88.0 % → 92.9 % | **−21.5 %** |
| Re-estimated EOQ + ROP | 86.1 % → **91.6 %** | 94.0 % → 96.9 % | **−28.1 %** |
| Forecast-driven (SES) | 83.9 % → **90.8 %** | 95.7 % → 96.3 % | −6.0 % |

Static policy, per-SKU: median −8.3 % cost, p = 0.008. On stationary demand the method reaches 93.5–96.9 %; the remaining gap on UCI is the Q4 ramp.

**Contribution 2: when to adapt.** With calibrated safety stock:
* Adaptive policies cost ~40 % less in total and halve stockout days, but the per-SKU difference vs static is not significant (p = 0.26).
* Adaptive is essential for trends and regime shifts, where static collapses to 10–29 % CSL and costs 3× more.
* Static is better for spiky demand (forecast-driven +12 %) and long, uncertain lead times with seasonality (+26 %).

**Contribution 3: honest forecasting evidence.** No model beat naive on pooled WAPE. The ML models were least accurate. Forecast accuracy did not predict inventory benefit (ρ = 0.27, p = 0.058).

# Limitations (short)

Sales ≠ demand (censoring); costs, lead times and stock are assumptions until a business imports its own; one year of data with the Q4 peak in the test half; achieved service ~91 % vs a 95 % target under that ramp. See `docs/LIMITATIONS.md`.
