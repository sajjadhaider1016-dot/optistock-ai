# Artifact description

OptiStock AI is a web application (Next.js + FastAPI + PostgreSQL) in which a business uploads its sales history and receives, for every product, a forecast, a safety stock, a reorder point, an order quantity respecting supplier and budget constraints, and a plain-language explanation — plus a simulator that replays history to show what each policy would have cost.

**Why it is a mathematical digital artifact, not an inventory website.** The product *is* the decision model. Every recommendation comes from stated formulas; uncertainty is estimated from out-of-sample errors rather than assumed; constraints are solved as an integer program; and consequences are measured in a controlled simulation with identical demand for every policy. Remove the mathematics and nothing useful remains — there is no stock-keeping CRUD at its core.

# Mapping to the CDAO judging dimensions

(Dimensions as listed in the announcement summary provided to us; no official scoring weights are assumed.)

| Dimension | Where the artifact demonstrates it |
|---|---|
| Problem validation | `01_problem_and_validation.md`; real data analysis (lumpy demand, closed days); explicit plan for SME interviews and a pilot — clearly marked as not yet done |
| Mathematical reasoning | EOQ, safety stock with lead-time variance, loss-function fill rate, MILP, rolling-origin evaluation, paired statistics, ablation design (`docs/MATHEMATICAL_MODEL.md`) |
| Artifact functionality | working app: 7 pages, auth, uploads, exports; 95 backend + 16 frontend + 4 end-to-end tests passing |
| Measurable value | benchmark tables with p-values; honest negative result (forecasting vs re-estimation) |
| Pitch quality | 5-minute demo below; landing page reads live results |

# Pitch outline (≈ 4 minutes + demo)

1. **Hook (20 s)**: "Every shop owner answers one question daily: how much should I reorder? Most answer it from memory."
2. **Problem (40 s)**: cash locked in stock vs lost sales; reorder levels never revisited; show UCI demand chart — lumpy, seasonal.
3. **Approach (60 s)**: forecast → uncertainty from real errors → ROP/EOQ → constrained optimization → simulation before trusting it.
4. **Demo (see script)**.
5. **Evidence (60 s)**: −8.9 % median cost vs static policy, fill 88 % → 96 %; then the twist — the ablation shows the gain comes from *re-estimating*, not from smarter forecasting; ML was the worst forecaster.
6. **Honesty (20 s)**: where it fails; costs simulated; validation plan with Multan SMEs.
7. **Close (20 s)**: "Mathematics that tells you what to order — and when not to trust it."

# 5-minute demo script

| Time | Action | Say |
|---|---|---|
| 0:00 | Landing page, move the lead-time slider in the calculator | "Safety stock grows with √L — and much faster when the supplier is unreliable." |
| 0:30 | *Open the app* → *Enter demo workspace* | "Private workspace with real UK retail sales; nothing to install." |
| 0:50 | Dashboard: banner + KPIs | "28 products are at their reorder point. Note the banner — stock and costs are assumptions until the owner enters theirs." |
| 1:20 | Data Management → quality report | "541,909 lines; every exclusion counted — including an 80,995-unit order that was cancelled the same day." |
| 1:50 | Forecasting → POPCORN HOLDER, SES, 30 days → *Compare models* | "Forecasts are judged on held-out weeks against naive baselines. Here simple methods win; the ML models overfit." |
| 2:40 | Inventory Planning → click a row | "Position = on-hand + on-order − backorders; ROP = forecast lead-time demand + safety stock; each step explained." |
| 3:10 | Optimization Lab → drag service level and lead-time σ | "Everything re-solves: EOQ, ROP, cost curves, simulated policies." Switch to *Multi-product plan*, budget £1,500 → optimize: "the solver decides which products get scarce money." |
| 4:00 | Policy Simulator → *Run simulation* | "Same demand, same lead times, four policies: static policy runs out in Q4; adaptive ones don't." |
| 4:30 | Research & Evidence → paired tests → download PDF | "Forecast-driven beats static on 34/50 products (p = 0.0065) — but not the re-estimated ablation (p = 0.81). That is our real finding." |

Backup: if the network fails, run locally (`README.md`), or show `docs/screenshots/`.

# Judge FAQ

* **Is the cost saving real?** No — it is simulated on real demand with assumed costs and lead times. We say so on every page.
* **Why not use MAPE?** Undefined on zero-demand days, which are frequent; we use WAPE, MASE, MAE, RMSE and bias.
* **How do you prevent data leakage?** Backtests train only on data before each fold origin; features use strictly past values (unit-tested); the simulator re-estimates only from data up to the current day (tested by perturbing future demand).
* **Is the comparison fair?** Identical demand, starting stock, sampled lead times and costs for every policy (common random numbers), asserted in tests.
* **Why does naive beat machine learning?** ~300 days of lumpy SKU data; tree models overfit and over-forecast (+15 % to +32 % bias). We report it rather than hide it.
* **So is forecasting useless?** On this data, the inventory benefit came from frequent re-estimation; better point accuracy did not translate into lower cost (ρ = −0.02). Forecast-driven did help most on trends, regime shifts and seasonal demand with short lead times.
* **Cycle service level vs fill rate?** CSL = probability a replenishment cycle has no stockout; fill rate = share of demand served. Reported separately.
* **Why MILP?** Budget and storage couple products; integer packs and MOQ make it combinatorial. HiGHS solves the 60-product instance in well under a second.
* **What would change with real business data?** Replace assumed costs and lead times per product (editable in the app), rerun the simulator; the validation plan describes the pilot.
* **Security?** Argon2id passwords, httpOnly session cookie, server-side tenant scoping (tested), rate limiting, upload validation.

# Poster outline (A1 portrait)

1. Title band — OptiStock AI · Intelligent Inventory. Mathematical Decisions. · CDAO 2027, BZU Multan
2. Problem & research question (left column top)
3. Data: UCI Online Retail + cleaning funnel (541,909 → 519,735 rows) and demand-class chart
4. Method pipeline graphic: forecast → σ from errors → SS/ROP/EOQ → MILP → simulation
5. Key equations box
6. Results: policy table + service-level vs cost frontier chart + paired-test table
7. The twist: ablation result (p = 0.81) and accuracy-vs-benefit scatter (ρ = −0.02)
8. Where it fails (robustness table excerpt)
9. Limitations & validation plan
10. QR code to the deployed app / repository (add after deployment)
