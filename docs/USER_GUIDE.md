# User Guide

## Getting in

* **Demo**: Sign in page → *Enter demo workspace*. You get a private, temporary workspace with 60 real UCI products. Nothing you do there is visible to anyone else.
* **Forgot password**: *Forgot your password?* sends a single-use link valid for 30 minutes. Resetting signs out every other session.
* **Your own workspace**: *Create one* → organization, email, password (≥ 10 characters, an uppercase letter and a digit). You land in Data Management.

## Guided tour

The **Guided tour** button (bottom right of every app page) lists the seven steps of the 5-minute demo, ticks each step off as you visit it, and shows what to point out on the current page.

## 1. Data Management

1. Drop a CSV/XLSX of sales lines (or *Choose file*). You see the row count, detected column mapping and a preview.
2. Correct the mapping if needed (`sku`, `date`, `quantity` are required; `price`, `invoice`, `customer` improve cleaning).
3. Choose the currency the prices are in (*Prices are in*: rupees by default for a new workspace). Amounts are labelled in that currency; nothing is converted. Cost assumptions use local defaults (e.g. Rs 2,000 per order) until you import your own.
4. *Validate & import*. The quality report lists every flag (cancellations, reversed sales, duplicates, invalid prices…) with counts — nothing is dropped silently.
5. Switch between datasets in *Import history*; the app’s currency follows the active dataset. The active dataset drives every other page.

## 2. Dashboard

KPIs computed from the active dataset: products, inventory value (Σ on-hand × unit cost), products at/below reorder point, products whose days of cover are shorter than their lead time, recent forecast accuracy, recommended orders and the demand ranking. A banner tells you when on-hand stock and costs are still assumptions.

## 3. Demand Forecasting

Pick a product, a model (or *Auto*) and a horizon (7/30/90 or custom ≤ 180). *Run forecast* shows history, held-out backtest forecasts (dashed orange), the forecast and its empirical interval. The accuracy table compares the model with naive and seasonal-naive baselines on the **same folds**. *Compare models* backtests all seven. Download the forecast CSV or chart data.

## 4. Inventory Planning

**Bring your own numbers first.** In *Your stock levels & supplier terms*, click *Template CSV*. It contains every product with its current (assumed) values. Fill in your real on-hand stock, unit cost, ordering cost, holding rate, shortage cost, lead time and its variability, MOQ, pack size and target service level. Then *Upload*. The file is checked row by row and problems are listed with row numbers; nothing changes until you click *Apply*. A service level can be written as `0.95` or `95`.

**Send the order.** *Send order on WhatsApp* (top right) turns every recommended order into a purchase-order message. Optionally type the supplier’s number (a local `0300…` number works); WhatsApp opens with the message ready for you to check and send. *Copy text* works for SMS or e-mail. The Multi-product plan in the Optimization Lab has the same button.

**Safety stock method.** *Empirical (bootstrap)* is the default. It sizes safety stock from the actual distribution of demand (or forecast errors) over the lead time, including lumpy orders, closed days and lead-time variability. *Normal formula* is the textbook z·σ·√L, kept for comparison.

The table shows status, inventory position, demand rate, lead time, safety stock, ROP, EOQ and the recommended order for every product. Toggle *forecast-based* vs *traditional* demand estimates and override the service level. Click a row for the full derivation, warnings and the parameter form: enter your real on-hand stock, costs, lead time, MOQ and pack size and press *Save & recalculate*. *Record purchase order* adds the quantity to on-order, so the next recommendation accounts for it.

## 5. Optimization Lab

* **Single-product lab**: move any slider (demand scenario, lead time and its uncertainty, service level, S, H, p, storage cap, budget per order). The model re-solves and the simulation re-runs automatically. You see the recommended policy, Q*, ROP, expected fill rate and annual cost, a cost-vs-Q curve, service-level and lead-time sensitivity, a ±25 % tornado, simulated cost/service comparison and the inventory trajectory.
* **Multi-product plan**: set a purchasing budget and storage capacity; the MILP allocates orders across all products. Rows where the optimum is below the unconstrained need are highlighted with the binding constraint. Export to CSV.

## 6. Policy Simulator

Choose a product (real history) or a synthetic scenario, adjust lead time, service level, lost sales vs backorders, forecaster, cadence and seed, then *Run simulation*. Four policies run on identical demand: baseline, static EOQ/ROP, the re-estimation ablation and forecast-driven. Read the comparison table (best value in bold), cost breakdown, fill rate vs cycle service level, and the daily trajectory with orders (▲) and stockouts (✕). Export the daily CSV; reopen past runs from *Simulation history*.

## 7. Research & Evidence

Read the stored benchmark: findings, forecasting and policy tables, paired statistical tests, the service-level/cost frontier, robustness on synthetic scenarios, failure cases, limitations and reproducibility details. Download the experiment JSON or the PDF research summary.

## Reading the numbers responsibly

* Costs shown for the UCI data are **simulated under assumed costs and lead times**; they are not savings any real retailer achieved.
* *Fill rate* (share of demand served) and *cycle service level* (share of cycles without stockout) are different measures.
* Warnings about intermittent or lumpy demand mean the normal-distribution formulas are approximate — use the simulator to check the service you actually get.
