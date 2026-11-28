# Security & privacy

This document lists what OptiStock AI protects against, how, and how each control is tested. The user-facing notice is in the app at `/privacy` (`frontend/app/privacy/page.tsx`).

## Threat model (what we defend against)

| Threat | Control | Test |
|---|---|---|
| Password guessing on one account | per-account lockout: 10 failed logins in 15 min → 429 with `Retry-After`, from any IP | `test_login_lockout_per_account` |
| Credential stuffing / bulk guessing | per-client limit: 60 login attempts / 15 min | `throttle.enforce` on `login_ip` |
| Weak passwords | ≥ 10 chars, uppercase + digit, ≥ 5 distinct characters; refuses common passwords, anything containing "password"/"qwerty" or the e-mail name; same rule in the browser (Zod) and the server | `test_password_policy` |
| Stolen session cookie after sign-out | logout stores the token id (`jti`) in `revoked_tokens`; the cookie is refused afterwards | `test_logout_revokes_the_token_server_side` |
| Lost or shared device | "Sign out everywhere" bumps `users.session_epoch`, invalidating every existing session; password change/reset do the same | `test_sign_out_everywhere` |
| Forged tokens | HS256 with a required production secret; `exp`, `iat`, `sub` required; `alg=none` refused | `test_forged_and_malformed_tokens_rejected` |
| Cross-site request forgery | `SameSite=Lax` cookie **and** an Origin check: state-changing requests from another origin get 403 | `test_cross_site_writes_refused` |
| Reading another workspace's data | every query is scoped by `organization_id` on the server | `test_tenant_isolation` (test_api.py), `test_export_contains_only_my_data` |
| Demo-mode flooding the database | demo creation limited to 15 / hour per client and a global cap of `MAX_ACTIVE_DEMOS` (300); demos deleted after 24 h | `test_demo_creation_is_rate_limited_and_capped` |
| Mass sign-ups | 10 registrations / hour per client; global brake at 300 / hour | `test_register_rate_limited_per_client` |
| Account enumeration | forgot-password always returns the same generic message; at most 3 reset e-mails per address per hour | E2E "forgot password" test |
| Malicious uploads | `.csv`/`.xlsx` only; content is sniffed (an `.xlsx` must be a real ZIP container, a `.csv` must not be binary); `defusedxml` guards the Excel XML parser; size and row limits | `test_upload_content_is_sniffed` |
| Spreadsheet formula injection | exported cells starting with `= + - @` are prefixed with `'` | — |
| Clickjacking, MIME sniffing, leaks via cache | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`, `nosniff`, `Cache-Control: no-store` on every API response, COOP/CORP `same-origin`, HSTS in production | `test_security_headers` |
| API reconnaissance | `/docs` and `/openapi.json` are disabled in production (`EXPOSE_API_DOCS=false`) | `test_api_docs_hidden_in_production` |
| SQL injection | SQLAlchemy ORM / bound parameters only | — |
| Leaked secrets | secrets live only in environment variables; production refuses the development `SECRET_KEY`; git history scanned (placeholders only); the database password was rotated on 28 Nov 2026 | — |
| Vulnerable dependencies | `pip-audit` and `npm audit` (0 known vulnerabilities on 28 Nov 2026) | — |

Rate limits are stored in PostgreSQL (`security_events`), so they hold across serverless instances. Keys are HMAC-SHA256 hashes of the e-mail or IP under the server secret, so the security log never contains a raw e-mail or IP address, and entries are deleted after 24 hours (`test_security_log_stores_no_raw_identifiers`). Client IP is the left-most `X-Forwarded-For` entry set by Vercel's edge.

## Privacy (data minimisation and user rights)

* **Stored:** e-mail, optional name, workspace name, Argon2id password hash; daily sales totals per product; product names, prices, stock levels and supplier terms; forecast/simulation run summaries.
* **Never stored:** the uploaded file, its transaction lines and customer IDs (processed in memory, then discarded).
* **No trackers:** no analytics, ads or third-party cookies; one essential `HttpOnly`, `Secure` session cookie.
* **Right of access / portability:** `GET /api/v1/auth/export` (Settings → Download my data) returns everything stored for the workspace as JSON.
* **Right to erasure:** `DELETE /api/v1/auth/account` with `{"confirm": "DELETE", "password": …}` (Settings → Delete workspace; owner only) removes the workspace and all of its rows through `ON DELETE CASCADE` (`test_delete_account_erases_everything`).
* **Retention:** demo workspaces 24 h; security log 24 h; own workspaces until deleted.
* **Location:** Vercel (Oregon, pdx1) and Neon PostgreSQL (AWS us-west-2); TLS in transit.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | — (required in production) | signs sessions and hashes security-log keys |
| `RATE_LIMITS_ENABLED` | `true` | turn throttling off only for automated tests |
| `MAX_ACTIVE_DEMOS` | `300` | global cap on live demo workspaces |
| `EXPOSE_API_DOCS` | `false` | show `/docs` in production |
| `CORS_ORIGINS` | — | origins allowed to make credentialed / state-changing calls |
| `MAX_UPLOAD_MB` | `25` (`4` on Vercel, its request-body limit) | upload size limit, shown in the UI |

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository (Security → Report a vulnerability) rather than a public issue.
