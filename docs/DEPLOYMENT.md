# Deployment

**Status: live.**

| Part | Where | URL |
|---|---|---|
| Frontend (Next.js) | Vercel project `optistock-ai` | https://optistock-ai-pearl.vercel.app |
| API (FastAPI) | Vercel project `optistock-api`, Python function, region `pdx1` | https://optistock-api.vercel.app (docs at `/docs`) |
| Database | Neon PostgreSQL 17, `aws-us-west-2`, database `optistock` | (secret, in Vercel env) |

Verified after deployment: health check reports the database connected; the 8 end-to-end tests pass against the live site (`E2E_BASE_URL=https://optistock-ai-pearl.vercel.app npx playwright test`). The API region is pinned next to the database: before that, the dashboard took 13 s; after, about 3 s. The first request after a quiet period takes about 10 s (function cold start), so open the site once before a demo.

How it was deployed (repeatable):

```bash
vercel link --project optistock-api        # repository root: api/index.py + vercel.json
vercel env add DATABASE_URL production     # Neon connection string; also SECRET_KEY, ENVIRONMENT=production, COOKIE_SECURE=true
DATABASE_URL=... alembic -c backend/alembic.ini upgrade head   # migrations run from a workstation
vercel deploy --prod
cd frontend && vercel link --project optistock-ai && vercel env add BACKEND_URL production && vercel deploy --prod
```

Schema changes ship as Alembic migrations run against Neon before deploying the API (`0002_dataset_currency` added the per-dataset currency). A scheduled GitHub workflow (`.github/workflows/keep-warm.yml`) pings the site every 10 minutes to avoid cold starts.

The Render route below remains available as an alternative.

Target topology: **Vercel** (Next.js) → same-origin rewrite → **Render** (FastAPI) → **Render PostgreSQL** (or Neon/Supabase).

## 1. Push to GitHub

```bash
git remote add origin https://github.com/<you>/optistock-ai.git
git push -u origin main
```

Decide on visibility first: the repository contains only public UCI-derived data and no secrets (`.env` is git-ignored).

## 2. Backend + database on Render

1. Render dashboard → **New → Blueprint** → select the repository. `render.yaml` creates:
   * `optistock-db` (PostgreSQL) and
   * `optistock-api` (Python web service, `rootDir: backend`).
2. Render generates `SECRET_KEY` and injects `DATABASE_URL`. Set `CORS_ORIGINS` to your Vercel URL.
3. `preDeployCommand: alembic upgrade head` runs migrations on every deploy.
4. Health check: `GET /api/v1/health` must return `{"status": "ok", "database": true}`.

Environment variables (see `.env.example`):

| Variable | Production value |
|---|---|
| `ENVIRONMENT` | `production` (enforces a strong `SECRET_KEY`, HSTS) |
| `DATABASE_URL` | from the managed database (`postgres://` and `postgresql://` are both accepted) |
| `SECRET_KEY` | ≥ 32 random chars (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `COOKIE_SECURE` | `true` |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app` |
| `APP_URL` | `https://<your-app>.vercel.app` (password-reset links) |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | optional: any SMTP provider (e.g. Brevo, Mailgun, SES) to send password-reset e-mails |
| `WEB_CONCURRENCY` | uvicorn workers (default 2) |

Alternative: any Docker host — `backend/Dockerfile` (runs migrations, then uvicorn on `$PORT`).

## 3. Frontend on Vercel

1. Vercel → **Add New Project** → import the repository → **Root Directory: `frontend`**.
2. Environment variable `BACKEND_URL = https://optistock-api.onrender.com` (server-side only; used by the `/api/v1/*` rewrite).
3. Deploy. Because the browser only calls the Vercel origin, the session cookie is first-party.

## 4. Post-deploy verification (do not skip)

A successful local build does not prove the deployment works. Check, in order:

- [ ] `https://<api>/api/v1/health` → `status: ok`, `database: true`
- [ ] `https://<app>/` landing page loads, calculator responds
- [ ] Landing "Latest benchmark" panel shows numbers (experiment files shipped with the backend)
- [ ] **Enter demo workspace** → dashboard shows 60 products
- [ ] Run a forecast, open Inventory Planning, run a simulation, download the PDF
- [ ] Register a real account in a private window; confirm it cannot see the demo workspace
- [ ] *Forgot your password?* → e-mail arrives (SMTP configured) → reset works → old session is signed out
- [ ] Inventory Planning → *Template CSV* → upload with one changed lead time → *Apply* → value updated
- [ ] Response headers include `Strict-Transport-Security` and `X-Frame-Options: DENY`
- [ ] Run the E2E suite against production: `E2E_BASE_URL=https://<app> npx playwright test`

## 5. Operations

* **Free-tier cold starts**: Render free services sleep; the first request can take ~30–60 s. Warm the service before a live demo.
* **Demo workspaces** (one organization per demo session) are deleted automatically once older than `DEMO_TTL_HOURS`, checked whenever a new demo starts.
* **Error monitoring (recommended)**: Sentry for FastAPI (`sentry-sdk[fastapi]`) and Next.js; alert on 5xx rate and health-check failures. Logs include `X-Request-ID` for correlation.
* **Scaling out**: the auth rate limiter and forecast cache are in-process; use Redis for both before running multiple backend instances.

## 6. Local full stack with PostgreSQL

```bash
docker compose up --build      # db:5432, backend:8000, frontend:3000
```
