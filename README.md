# OptiStock AI

**Intelligent Inventory. Mathematical Decisions.**

**Live app:** https://optistock-ai-pearl.vercel.app (click *Try the demo workspace*) · **API:** https://optistock-api.vercel.app/docs

A forecasting-driven inventory decision-support platform built as an industrial digital artifact for the **CASPAM Digital Artifact Olympiad (CDAO 2027), Bahauddin Zakariya University, Multan**. It combines demand forecasting, classical inventory mathematics, constrained optimization and day-by-day historical simulation in a working web application, backed by a reproducible benchmark on real retail data.

![Dashboard](docs/screenshots/dashboard.png)

## Research problem

> Can a forecasting-driven inventory optimization policy reduce total inventory operating costs while maintaining a target customer service level compared with traditional inventory management policies, and where does it fail?

### What we actually found (50 real UCI products, simulated costs)

| | Result |
|---|---|
| **Distribution-free safety stock** (block bootstrap + lead-time sampling + review undershoot) vs the textbook normal formula | achieved cycle service **75.8 % → 90.5 %** (static policy), **86.1 % → 91.6 %** (re-estimated), **83.9 % → 90.8 %** (forecast-driven); total cost **−21.5 %, −28.1 %, −6.0 %**; static policy cheaper per SKU, median −8.3 % (p = 0.008) |
| Adaptive vs static policy | ~40 % lower total cost and fewer stockouts (2.0 vs 3.1 days/SKU), driven by SKUs with a Q4 ramp. Per-SKU difference not significant (p = 0.26) once safety stock is calibrated. |
| Forecast accuracy | no model beat naive on pooled WAPE (0.969); random forest and gradient boosting were least accurate |
| Where forecast-driven fails | spiky demand (+12 %), seasonal demand with long uncertain lead times (+26 %); where it is essential: trends and regime shifts (static collapses to 10–29 % CSL) |
| Remaining gap | ~91 % achieved vs 95 % target under the Q4 ramp; 93.5–96.9 % on stationary demand |

Full tables: [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md). Costs are simulated under stated assumptions, not observed savings ([docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

## Key features

* **Data pipeline**: CSV/XLSX ingestion, column auto-detection and mapping, record-level flags (cancellations, sales reversed by cancellations, duplicates, invalid prices, service codes), daily aggregation with zero days, Syntetos–Boylan demand classification, quality report.
* **Forecasting**: naive, seasonal naive, moving average, SES, Croston-SBA, random forest, gradient boosting; leakage-safe features; rolling-origin evaluation (MAE, RMSE, WAPE, bias, MASE); empirical prediction intervals with measured calibration.
* **Inventory math**: EOQ, distribution-free safety stock (default) or the normal formula, forecast-based reorder points, inventory position, MOQ/pack/budget/capacity-aware order quantities with explanations, analytic cost model, fill rate vs cycle service level.
* **Optimization**: multi-product MILP (SciPy/HiGHS) under budget and storage capacity; single-product Optimization Lab that re-solves live, with cost curves, service/lead-time sensitivity and a tornado chart.
* **Simulator**: discrete-time, lost sales or backorders, stochastic lead times with common random numbers, four policies (baseline, static, re-estimation ablation, forecast-driven).
* **Evidence**: seeded benchmark → JSON/CSV; Research page, Jupyter notebook and PDF report all read the same files.
* **Made for local shops**: prices in rupees (each dataset keeps its own currency), and the reorder list goes to a supplier as a ready-to-send WhatsApp purchase order.
* **Your own numbers**: bulk CSV/XLSX import of on-hand stock, costs, lead times, MOQ and pack sizes (template pre-filled with current values, validated with a dry run, never partially applied).
* **Product**: secure multi-tenant auth (Argon2id, httpOnly JWT cookie, RBAC, password reset with single-use links, sessions revoked on password change), self-cleaning demo workspaces, CSV/JSON/PDF exports.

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

## Quick start (one command)

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1     # Windows
```

```bash
./start.sh                                                # macOS / Linux
```

It installs everything on first run, migrates the database, starts the API (:8000) and the app (:3000), and opens the browser. Click **Try the demo workspace**, then the **Guided tour** button (bottom right) walks through the 5-minute demo.

## Run locally (manual)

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
cd backend && pytest -q                           # 108 tests: math known-answers, empirical safety stock, forecasting, simulation, MILP, data, API/auth/tenancy
cd frontend && npm test                           # 19 unit/component tests
cd frontend && npx playwright test                # 8 E2E tests (needs backend :8000 and frontend :3000 running)
```

## Reproduce the experiments

```bash
python scripts/run_benchmark.py --products 50 --id my_run    # ~12 min
python scripts/run_benchmark.py --quick                       # ~10 s smoke run
jupyter notebook research/notebooks/reproduce_findings.ipynb  # recomputes headline statistics independently
```

## Deployment

**Deployed:** frontend on Vercel (https://optistock-ai-pearl.vercel.app), FastAPI as a Vercel Python function in `pdx1` (https://optistock-api.vercel.app), managed PostgreSQL 17 on Neon (us-west-2). The full end-to-end suite passes against the live site. Render and Docker configurations are also included. Details: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Security & privacy

Per-account lockouts, database-backed abuse limits, server-side session revocation, CSRF origin checks, strict security headers, upload content sniffing, and self-service data export and permanent deletion. Details and the tests behind each control: [docs/SECURITY.md](docs/SECURITY.md).

## Limitations

Sales are treated as demand; inventory, lead-time and cost data are assumptions until you import your own; only one year of history; ~91 % achieved service vs a 95 % target under the Q4 ramp; ML forecasters underperform on this data; no background job queue. Full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Competition package

[competition/](competition/) — problem statement, validation plan, formulation, methodology, results, pitch outline, 5-minute demo script, judge FAQ, poster outline.

## Licence & data

Code: MIT ([LICENSE](LICENSE)). UCI Online Retail data: Chen, D. (2015), UCI Machine Learning Repository, https://doi.org/10.24432/C5BW33, CC BY 4.0.
