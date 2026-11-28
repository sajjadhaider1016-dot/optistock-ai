# Limitations

Stated plainly so that judges, users and future contributors can calibrate trust.

## Data

1. **Sales are treated as demand.** The UCI data record what was sold, not what customers wanted; demand lost to the retailer's own stockouts is invisible (censored demand). All policies are evaluated against the same censored series, so comparisons are fair to each other but optimistic in absolute terms.
2. **No operational data in the source.** On-hand stock, lead times, ordering/holding/shortage costs and unit costs are assumptions (see `DATASET.md`). Every cost figure is a **simulated** outcome under those assumptions — not a saving any real business achieved.
3. **One year of history (374 days).** Annual seasonality appears once, and the Q4 peak falls entirely inside the evaluation half, which penalises static policies. Results may differ with a different split or more history.
4. **Top-volume SKUs only, mostly lumpy.** 33 of 50 benchmark SKUs are *lumpy* (closed days, wholesale orders). Slow movers were not evaluated.

## Methods

5. **Normal lead-time-demand approximation.** Safety-stock and fill-rate formulas assume approximately normal lead-time demand. On this data no policy reached its 95 % cycle-service-level target (achieved 76–89 %). The app warns when the assumption is weak; it does not yet offer bootstrap or Poisson/negative-binomial safety stock.
6. **σ aggregation assumes uncorrelated forecast errors.** $\sigma_e\sqrt{L}$ understates lead-time error if errors are autocorrelated.
7. **ML models underperform here.** Random forest and gradient boosting were the least accurate forecasters (WAPE 1.19 and 1.12) with ~300 training days; they are included for comparison, not recommended.
8. **Forecasting skill did not drive the inventory benefit.** The re-estimation ablation matched the forecast-driven policy (p = 0.81). The value demonstrated is *adaptive re-estimation*, not superior prediction.
9. **Fixed policy hyper-parameters.** Refit cadence (7 d), rolling window (90 d), baseline review period (14 d) and initial stock rule were set a priori, not tuned per product.
10. **MILP shortage term is a linear proxy.** The coverage gap is charged at the EOQ cycle rate; it is not an expected-shortage function. The single-period plan does not look ahead across multiple order cycles.
11. **Prediction intervals are empirical** (backtest residual quantiles) and calibrated on a single held-out fold of 28–90 days; coverage estimates are noisy.

## Simulation scope

12. Single echelon, single supplier per product, no quantity discounts, no perishability/obsolescence, no capacity limit inside the simulator (capacity is enforced in the optimizer and lab only), orders arrive complete.

## Product / engineering

13. **Password reset is not implemented** (needs an email provider); users can change their password while signed in.
14. **No background job queue.** Heavy runs (ML forecaster in simulation ≈ 10 s/product) execute synchronously; the proxy timeout is 180 s.
15. **In-process rate limiting and caching.** Correct for a single instance; use Redis before scaling horizontally.
16. **Demo workspaces are not auto-purged**; see `DEPLOYMENT.md` for the cleanup query.
17. **PostgreSQL paths are exercised in CI only.** Local verification used SQLite (no Docker daemon was available); the CI workflow runs migrations and the full test suite on PostgreSQL 16 but has not yet been executed because the repository has not been pushed.
18. **Not deployed.** Deployment configuration is complete, but no live URL exists until credentials are provided.
