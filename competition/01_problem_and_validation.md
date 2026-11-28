# 1. Problem statement

Small and medium retailers and distributors (including Multan's wholesale and retail markets) typically set reorder levels by habit or a spreadsheet average and rarely revisit them. Too much stock locks up working capital and space; too little loses sales and customers. Demand shifts with seasons (Eid, wedding season, school terms), promotions and supplier delays — exactly when static rules fail.

**Research question.** Can a forecasting-driven inventory policy reduce total inventory operating cost while maintaining a target service level, compared with traditional policies — and under what demand conditions does it fail?

**Artifact.** OptiStock AI: a working web application that turns a sales ledger into auditable reorder decisions, and a reproducible benchmark that measures whether those decisions are better.

# 2. Problem validation plan

What is already evidenced vs what still needs field validation:

| Claim | Evidence now | Validation still needed |
|---|---|---|
| Demand is volatile and hard to forecast at SKU level | UCI data: 3,048/3,906 SKUs lumpy; best pooled WAPE ≈ 97 % | Same analysis on local SME data |
| Static reorder rules underperform when demand shifts | Static EOQ/ROP fill rate 88 % vs 94–96 % for adaptive policies (simulated) | Interviews: how often do SMEs update reorder levels? |
| SMEs lack tools | — (not yet evidenced) | Survey/interviews of 10–15 Multan businesses |
| Cost assumptions are realistic | Assumed (documented) | Collect actual ordering costs, lead times, margins |

**Planned validation steps (not yet carried out — no results are claimed):**

1. **Interviews (10–15 businesses)**: pharmacies, garment and hardware wholesalers in Multan. Questions: how reorder decisions are made, how often stockouts happen, what an order costs, lead time variability, willingness to upload sales exports.
2. **Data pilot (2–3 businesses)**: import 12+ months of POS/ledger exports through the Data Management page; replace every assumed parameter with real values; rerun the simulator and the benchmark on their data.
3. **Shadow test (4–8 weeks)**: record OptiStock recommendations alongside actual orders; compare realised stockouts and stock levels. Report regardless of outcome.
4. **Success criteria defined in advance**: ≥ 3 % lower simulated cost at equal or better fill rate on the pilot data, and practitioners rate explanations as understandable (≥ 4/5).

# 3. Measurable value (what can honestly be claimed)

* On public data, under stated assumptions: adaptive (re-estimated) policies cut simulated cost by a median 8.9–12.4 % per SKU versus a static textbook policy and raised fill rate by 6–8 percentage points.
* The more useful practical message: **recompute reorder points regularly** — the artifact does this automatically and explains each number.
* Not claimed: any realised saving for a real business.
