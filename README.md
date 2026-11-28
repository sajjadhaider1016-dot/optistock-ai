# OptiStock AI

**Intelligent Inventory. Mathematical Decisions.**

A forecasting-driven inventory decision-support platform built as an industrial digital artifact for the **CASPAM Digital Artifact Olympiad (CDAO 2027), Bahauddin Zakariya University, Multan**. It combines demand forecasting, classical inventory mathematics, constrained optimization and day-by-day historical simulation in a working web application, backed by a reproducible benchmark on real retail data.

![Dashboard](docs/screenshots/dashboard.png)

## Research problem

> Can a forecasting-driven inventory optimization policy reduce total inventory operating costs while maintaining a target customer service level compared with traditional inventory management policies, and where does it fail?

### What we actually found (50 real UCI products, simulated costs)

| | Result |
|---|---|
| Dynamic forecast-driven vs static EOQ/ROP | cheaper on **34/50** products, median **−8.9 %** cost (Wilcoxon p = 0.0065); fill rate 95.7 % vs 88.0 % |
| Forecast-driven vs *re-estimated* EOQ/ROP (ablation) | **no significant difference** (24/50, median +0.6 %, p = 0.81). The gain comes from re-estimating parameters, not from forecasting skill. |
| Forecast accuracy | no model beat naive on pooled WAPE (0.969); random forest and gradient boosting were least accurate |
| Accuracy vs inventory benefit | Spearman ρ = −0.02 (p = 0.90) |
| Where it fails | stationary demand with long lead times (+5 %), seasonal demand with long uncertain lead times (+8.5 %), spikes (+2 %) |

Full tables: [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md). Costs are simulated under stated assumptions, not observed savings ([docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

## Key features

* **Data pipeline**: CSV/XLSX ingestion, column auto-detection and mapping, record-level flags (cancellations, sales reversed by cancellations, duplicates, invalid prices, service codes), daily aggregation with zero days, Syntetos–Boylan demand classification, quality report.
* **Forecasting**: naive, seasonal naive, moving average, SES, Croston-SBA, random forest, gradient boosting; leakage-safe features; rolling-origin evaluation (MAE, RMSE, WAPE, bias, MASE); empirical prediction intervals with measured calibration.
* **Inventory math**: EOQ, safety stock with demand and lead-time variability, forecast-based reorder points, inventory position, MOQ/pack/budget/capacity-aware order quantities with explanations, analytic cost model, fill rate vs cycle service level.
* **Optimization**: multi-product MILP (SciPy/HiGHS) under budget and storage capacity; single-product Optimization Lab that re-solves live, with cost curves, service/lead-time sensitivity and a tornado chart.
* **Simulator**: discrete-time, lost sales or backorders, stochastic lead times with common random numbers, four policies (baseline, static, re-estimation ablation, forecast-driven).
* **Evidence**: seeded benchmark → JSON/CSV; Research page, Jupyter notebook and PDF report all read the same files.
* **Product**: secure multi-tenant auth (Argon2id, httpOnly JWT cookie, RBAC), isolated demo workspaces, CSV/JSON/PDF exports.

## Architecture

```mermaid
flowchart LR
  B[Browser] --> N["Next.js 16 (Vercel)<br/>/api/v1 rewrite"] --> F["FastAPI (Render)"]
  F --> S[Service layer, tenant-scoped]
  S --> E["Math engines<br/>forecasting · inventory · optimization · simulation · data"]
  S <--> D[(PostgreSQL)]
  R[scripts/run_benchmark.py] --> E
  R --> X[[research/experiments/*.json]]
  F --> X
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Math: [docs/MATHEMATICAL_MODEL.md](docs/MATHEMATICAL_MODEL.md) · API: [docs/API.md](docs/API.md)

## Technology

Frontend: Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, shadcn/ui-pattern components (CVA + tailwind-merge), Recharts 3, Lucide, React Hook Form + Zod. Backend: Python, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, pandas, NumPy, SciPy (HiGHS MILP), scikit-learn, ReportLab. DB: PostgreSQL (SQLite for local dev). Tests: pytest, Vitest + Testing Library, Playwright.

## Screenshots

| Landing | Forecasting |
|---|---|
| ![](docs/screenshots/landing.png) | ![](docs/screenshots/forecasting.png) |
| **Policy simulator** | **Research & evidence** |
| ![](docs/screenshots/simulation.png) | ![](docs/screenshots/research.png) |

Optimization Lab (full page): [docs/screenshots/optimization-lab.png](docs/screenshots/optimization-lab.png)

## Run locally

Prerequisites: Python ≥ 3.11, Node ≥ 20.

```bash
cp .env.example .env                    # defaults work for local dev (SQLite)

# backend
cd backend
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000         # API docs: http://localhost:8000/docs

# frontend (new terminal)
cd frontend
npm install
npm run dev                                       # http://localhost:3000
```

Open http://localhost:3000 → **Open the app** → **Enter demo workspace**.

Full stack with PostgreSQL: `docker compose up --build`.

> Windows note: keep the repository at a short path (e.g. `C:\dev\optistock-ai`); some Python packages exceed the 260-character path limit in deeply nested folders.

### Dataset setup

The processed UCI files are committed in `datasets/processed/`. To rebuild them from the original source:

```bash
python scripts/prepare_uci.py        # downloads ~23 MB from the UCI repository if needed
```

See [docs/DATASET.md](docs/DATASET.md) for every cleaning decision and assumption.

## Tests

```bash
cd backend && pytest -q                           # 95 tests: math known-answers, forecasting, simulation, MILP, data, API/auth/tenancy
cd frontend && npm test                           # 16 unit/component tests
cd frontend && npx playwright test                # 4 E2E tests (needs backend :8000 and frontend :3000 running)
```

## Reproduce the experiments

```bash
python scripts/run_benchmark.py --products 50 --id my_run    # ~15 min
python scripts/run_benchmark.py --quick                       # ~10 s smoke run
jupyter notebook research/notebooks/reproduce_findings.ipynb  # recomputes headline statistics independently
```

## Deployment

Prepared for Vercel (frontend) + Render (backend + PostgreSQL) via `render.yaml`, `frontend/vercel.json`, Dockerfiles and GitHub Actions CI. **Not yet deployed** — see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the exact steps and post-deploy checklist.

## Limitations

Sales are treated as demand; inventory, lead-time and cost data are assumptions; only one year of history; normal-approximation safety stock under-protects lumpy demand; ML forecasters underperform on this data; no password reset or background job queue. Full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Competition package

[competition/](competition/) — problem statement, validation plan, formulation, methodology, results, pitch outline, 5-minute demo script, judge FAQ, poster outline.

## Licence & data

Code: MIT ([LICENSE](LICENSE)). UCI Online Retail data: Chen, D. (2015), UCI Machine Learning Repository, https://doi.org/10.24432/C5BW33, CC BY 4.0.
