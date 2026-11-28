# API Reference

Base path `/api/v1`. Interactive OpenAPI docs: `http://localhost:8000/docs`.

* Authentication: `optistock_session` HttpOnly cookie (set by register/login/demo) or `Authorization: Bearer <token>`.
* Errors: `{"error": {"code": <int>, "message": "<text>", "details": [...]?}}` with the matching HTTP status.
* Every response carries `X-Request-ID`.

| Group | Method & path | Auth | Purpose |
|---|---|---|---|
| health | `GET` / `HEAD /health` | – | status, DB connectivity, version (HEAD for uptime monitors) |
| auth | `POST /auth/register` | – (rate-limited) | create organization + owner; sets cookie |
| | `POST /auth/login` | – (rate-limited) | sign in |
| | `POST /auth/demo` | – (rate-limited) | isolated demo workspace with UCI sample |
| | `POST /auth/logout` | – | revoke this session server-side and clear cookie |
| | `POST /auth/logout-all` | user | end every session of this user on every device |
| | `GET /auth/export` | user | download all workspace data as JSON (privacy: access/portability) |
| | `DELETE /auth/account` | owner/demo | `{confirm: "DELETE", password}`; permanently deletes the workspace and all its data |
| | `GET /auth/capabilities` | – | `{password_reset_email, max_upload_mb}` |
| | `GET /auth/me` | user | current user & organization, incl. `currency` and `active_dataset_currency` |
| | `POST /auth/change-password` | user | change password (revokes other sessions) |
| | `POST /auth/forgot-password` | – (rate-limited) | always 202 with a generic message; e-mails a 30-min single-use link if SMTP is configured |
| | `POST /auth/reset-password` | – (rate-limited) | `{token, new_password}`; token invalid after use or any password change |
| datasets | `GET /datasets` | user | list (import history) |
| | `GET /datasets/{id}` | user | detail + quality report |
| | `POST /datasets/preview` | writer | multipart `file` → columns, detected mapping, 15-row preview |
| | `POST /datasets/upload` | writer | multipart `file`, `name`, `mapping` (JSON), `max_products`, `currency` (PKR, GBP, USD, EUR, INR, AED, SAR; default: the workspace's) |
| | `POST /datasets/sample` | writer | `{"kind": "uci" \| "synthetic"}` |
| | `POST /datasets/{id}/activate` · `DELETE /datasets/{id}` | writer | select / delete |
| | `GET /datasets/{id}/demand-ranking` | user | top products by units |
| | `GET /datasets/public/uci-quality` | – | public quality report of the UCI sample |
| products | `GET /products?q=&page=&page_size=` | user | paginated list (active dataset) |
| | `GET /products/{id}` · `GET /products/{id}/series` | user | detail · daily demand |
| | `PATCH /products/{id}` | writer | costs, lead time, MOQ, pack, service level (validated bounds) |
| | `PUT /products/{id}/inventory` | writer | record on-hand / backorders |
| | `GET /products/parameters/template.csv` | user | current stock & parameters for every product (edit and re-upload) |
| | `POST /products/parameters/import` | writer | multipart `file`, `dry_run` → validates every row; applies all-or-nothing |
| | `GET/POST /products/{id}/purchase-orders` · `POST …/{po}/status?status=` | user/writer | open orders count toward inventory position |
| forecasting | `GET /forecasting/models` | – | model catalogue |
| | `POST /forecasting/run` | writer | `{product_id, model ("auto" allowed), horizon ≤ 180, n_folds, interval_level}` |
| | `POST /forecasting/compare` | user | rolling-origin comparison of models |
| | `GET /forecasting/runs` · `GET /forecasting/runs/{id}/export.csv` | user | history · CSV |
| inventory | `GET /inventory/recommendations?method=forecast\|historical&model=&service_level=&ss_method=empirical\|normal&status=` | user | plan for every product |
| | `GET /inventory/recommendations/export.csv` | user | CSV |
| | `GET /inventory/products/{id}/plan` | user | full derivation for one product |
| | `GET /inventory/summary` | user | dashboard KPIs |
| optimization | `POST /optimization/plan` | writer | `{budget, capacity, service_level, method, model}` → MILP plan |
| | `GET /optimization/runs/{id}/export.csv` | user | CSV |
| | `POST /optimization/lab` | user | single-product analytic + sensitivity + simulation |
| simulation | `GET /simulation/options` | – | policies, scenarios, forecasters |
| | `POST /simulation/run` | writer | `{product_id \| scenario, lead_time_days, lead_time_std_days, service_level, unmet_mode, forecaster, train_fraction, seed, …}` |
| | `GET /simulation/runs` · `GET /simulation/runs/{id}` · `…/export.csv` | user | history · detail · daily CSV |
| experiments | `GET /experiments` · `GET /experiments/{id}` · `…/export.json` | – | public benchmark results |
| reports | `GET /reports/research-summary.pdf?experiment=` | user | PDF generated from an experiment JSON |

Roles: `owner`, `analyst`, `demo` can write; `viewer` is read-only.

## Example

```bash
curl -c jar -X POST localhost:8000/api/v1/auth/demo
curl -b jar "localhost:8000/api/v1/products?page_size=1"
curl -b jar -X POST localhost:8000/api/v1/forecasting/run \
     -H 'Content-Type: application/json' -d '{"product_id": 1, "model": "ses", "horizon": 30}'
```
