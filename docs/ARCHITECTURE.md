# Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["Next.js 16 App Router<br/>React 19 · Tailwind 4 · Recharts"]
  end
  subgraph Vercel["Frontend host (Vercel)"]
    NX["Next.js server<br/>rewrites /api/v1/* → backend"]
  end
  subgraph Render["Backend host (Render)"]
    API["FastAPI<br/>auth · RBAC · validation · rate limits · CSRF"]
    SVC["Service layer<br/>tenant-scoped queries"]
    subgraph Engines["Pure math engines (no I/O)"]
      DP["data.pipeline<br/>clean · flag · aggregate"]
      FC["forecasting<br/>7 models · rolling origin · intervals"]
      INV["inventory.formulas<br/>EOQ · SS · ROP · costs"]
      OPT["optimization<br/>MILP (HiGHS) · lab"]
      SIM["simulation.engine<br/>4 policies · CRN"]
    end
  end
  DB[("PostgreSQL<br/>(SQLite locally)")]
  EXP[["research/experiments/*.json"]]
  BENCH["scripts/run_benchmark.py"]

  UI -- same-origin fetch, httpOnly cookie --> NX --> API --> SVC
  SVC --> DP & FC & INV & OPT & SIM
  SVC <--> DB
  BENCH --> FC & INV & SIM --> EXP
  API -- read-only --> EXP
```

## Principles

* **Math is separate from I/O.** `forecasting`, `inventory`, `optimization`, `simulation` and `data` contain pure functions/classes operating on NumPy/pandas objects. They know nothing about HTTP or the database and are unit-tested in isolation. The FastAPI routers only validate input, call the service layer and serialise output.
* **One engine, three consumers.** The web app, the benchmark script and the Jupyter notebook import the same modules, so the evidence describes exactly the code the user runs.
* **Tenant isolation on the server.** Every business table has `organization_id`; every query in `services/` and `api/` filters on the caller's organization, derived from the signed session token — never from client input. Cross-tenant access returns 404 (tested).
* **Same-origin proxy.** The browser only talks to the Next.js origin; Next rewrites `/api/v1/*` to the backend. The session cookie is therefore first-party (`HttpOnly`, `SameSite=Lax`, `Secure` in production) and CORS is not needed for the browser path.

## Backend layout

```
backend/app/
  api/            routers: auth, products, datasets, forecasting, inventory,
                  optimization, simulation, experiments, reports, health
  core/           config (env), database (SQLAlchemy engine/session), security (Argon2id, JWT)
  models/         SQLAlchemy entities (users, organizations, products, suppliers,
                  inventory_records, sales_transactions, purchase_orders,
                  forecast_runs, optimization_runs, simulation_runs, datasets, experiments)
  services/       datasets (import), inventory (plan per product, cached forecasts)
  data/           pipeline (ingest/clean/aggregate), synthetic (scenarios)
  forecasting/    models, features (leakage-safe), evaluation, pipeline
  inventory/      formulas
  optimization/   milp (multi-product), lab (single-product what-if)
  simulation/     engine (policies + simulator)
alembic/          migrations (0001_initial_schema)
tests/            pytest: formulas, forecasting, simulation, optimization & data, API
```

## Data model (simplified)

```mermaid
erDiagram
  ORGANIZATION ||--o{ USER : has
  ORGANIZATION ||--o{ DATASET : owns
  DATASET ||--o{ PRODUCT : contains
  PRODUCT ||--o{ SALES_TRANSACTION : "daily demand"
  PRODUCT ||--o{ INVENTORY_RECORD : "on-hand history"
  PRODUCT ||--o{ PURCHASE_ORDER : "on-order"
  SUPPLIER ||--o{ PRODUCT : supplies
  PRODUCT ||--o{ FORECAST_RUN : ""
  ORGANIZATION ||--o{ OPTIMIZATION_RUN : ""
  ORGANIZATION ||--o{ SIMULATION_RUN : ""
```

`sales_transactions` stores **daily aggregated** demand per product (complete calendar, zero days included) — the granularity every engine consumes. Raw uploaded rows are cleaned in memory and summarised in the dataset's `quality_report`; they are not persisted.

## Security controls

| Control | Implementation |
|---|---|
| Password storage | Argon2id via `pwdlib` (recommended parameters) |
| Sessions | HS256 JWT in an `HttpOnly` cookie, 12 h expiry (demo 24 h); `Secure` + HSTS in production |
| Authorization | server-side `organization_id` scoping on every query; roles `owner`, `analyst`, `viewer` (read-only), `demo` |
| Demo isolation | each demo session creates its own organization seeded with public data |
| Brute force & abuse | database-backed limits (per account lockout, per client, global demo cap); keys stored as HMAC hashes — see [SECURITY.md](SECURITY.md) |
| Session revocation | logout revokes the token id; "sign out everywhere" and password changes bump a per-user session epoch |
| CSRF | `SameSite=Lax` cookie plus Origin check on state-changing requests |
| Privacy | data export and permanent workspace deletion endpoints; raw uploads never stored |
| Input validation | Pydantic schemas with bounds on every numeric parameter; horizon ≤ 180 days; simulation ≤ 1,500 days |
| Uploads | extension allow-list (CSV/XLSX) plus content sniffing, `defusedxml`, configurable size limit (4 MB on Vercel), row limit, parsed as strings, client file names never used as paths |
| Path traversal | experiment ids matched against `^[A-Za-z0-9_-]{1,80}$` and resolved inside the experiments directory |
| SQL injection | SQLAlchemy ORM / bound parameters only |
| CSV injection | cells beginning with `= + - @` are prefixed with `'` in exports |
| Errors | structured `{error: {code, message}}`; unhandled exceptions logged with request id, generic 500 to clients |
| Headers | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` (both tiers); API adds `Cache-Control: no-store`, CSP `default-src 'none'`, COOP/CORP; docs hidden in production |
| Secrets | environment variables only; production refuses to start with the dev `SECRET_KEY` |

## Performance

* Forecast statistics per product are cached (`functools.lru_cache`, keyed by the series bytes and parameters), so dashboard/inventory pages compute 60 products in a few seconds on first load and instantly afterwards.
* CPU-heavy endpoints run in a thread pool (`run_in_threadpool`) to keep the event loop responsive.
* Index on `(product_id, date)` for series reads; organization indexes on every tenant table.
* Limits: horizon ≤ 180, simulation ≤ 1,500 days, ≤ 300 products per upload, MILP ≤ 2,000 products (greedy fallback beyond).
* Not implemented: a background job queue. Long runs (e.g. ML forecasters in simulation, ~10 s) execute synchronously with a 180 s proxy timeout.
