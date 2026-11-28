# Limitations

Stated plainly so that judges, users and future contributors can calibrate trust.

## Data

1. **Sales are treated as demand.** The UCI data record what was sold, not what customers wanted; demand lost to the retailer's own stockouts is invisible (censored demand). All policies are evaluated against the same censored series, so comparisons are fair to each other but optimistic in absolute terms.
2. **No operational data in the source.** On-hand stock, lead times, ordering/holding/shortage costs and unit costs are assumptions (see `DATASET.md`). Every cost figure is a **simulated** outcome under those assumptions — not a saving any real business achieved.
3. **One year of history (374 days).** Annual seasonality appears once, and the Q4 peak falls entirely inside the evaluation half, which penalises static policies. Results may differ with a different split or more history.
4. **Top-volume SKUs only, mostly lumpy.** 33 of 50 benchmark SKUs are *lumpy* (closed days, wholesale orders). Slow movers were not evaluated.

## Methods

5. **Service targets are approached, not fully met, under non-stationary demand.** The default distribution-free safety stock raises achieved cycle service from 76–86 % (normal formula) to 90.5–91.7 % against a 95 % target. On stationary demand it reaches 93.5–96.9 %. The remaining gap is the Q4 ramp, which no history-based estimate anticipates. The bootstrap also needs at least 2 × lead time of history and assumes the past error distribution persists. The *analytic* expected fill rate shown per product still uses the normal approximation.
6. **σ aggregation assumes uncorrelated forecast errors.** $\sigma_e\sqrt{L}$ understates lead-time error if errors are autocorrelated.
7. **ML models underperform here.** Random forest and gradient boosting were the least accurate forecasters (WAPE 1.19 and 1.12) with ~300 training days; they are included for comparison, not recommended.
8. **Forecasting skill did not drive the inventory benefit.** The re-estimation ablation matched the forecast-driven policy, and with empirical safety stock forecast-driven is not significantly cheaper than static per SKU (p = 0.26). The value demonstrated is *calibrated safety stock* plus *adaptive re-estimation* for trending items, not superior prediction.
9. **Fixed policy hyper-parameters.** Refit cadence (7 d), rolling window (90 d), baseline review period (14 d) and initial stock rule were set a priori, not tuned per product.
10. **MILP shortage term is a linear proxy.** The coverage gap is charged at the EOQ cycle rate; it is not an expected-shortage function. The single-period plan does not look ahead across multiple order cycles.
11. **Prediction intervals are empirical** (backtest residual quantiles) and calibrated on a single held-out fold of 28–90 days; coverage estimates are noisy.

## Simulation scope

12. Single echelon, single supplier per product, no quantity discounts, no perishability/obsolescence, no capacity limit inside the simulator (capacity is enforced in the optimizer and lab only), orders arrive complete.

## Product / engineering

13. **Password-reset e-mails need SMTP configuration.** The reset flow is implemented, but without `SMTP_*` settings the link is only written to the server log (development).
14. **No background job queue.** Heavy runs (ML forecaster in simulation ≈ 10 s/product) execute synchronously; the proxy timeout is 180 s.
15. **Rate limits live in PostgreSQL; the forecast cache is in-process.** Limits hold across serverless instances; a very high-traffic deployment would move both to Redis. Uploads on Vercel are limited to 4 MB by its request-body limit (larger files need the Docker deployment).
16. **Demo workspaces** are purged automatically after `DEMO_TTL_HOURS` (checked whenever a new demo starts).
17. **PostgreSQL** is verified in CI (migrations and the full backend suite on PostgreSQL 16) and in production (PostgreSQL 17 on Neon); local development uses SQLite.
18. **Free-tier hosting.** The serverless API cold-starts in about 10 s after idle periods, and the in-process forecast cache resets with each new function instance.
