#!/usr/bin/env bash
# OptiStock AI — one-command local start (macOS / Linux):  ./start.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
command -v python3 >/dev/null || { echo "Install Python 3.11+"; exit 1; }
command -v npm >/dev/null || { echo "Install Node.js 20+"; exit 1; }
cd "$ROOT/backend"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
.venv/bin/python -m alembic upgrade head
cd "$ROOT/frontend"
[ -d node_modules ] || npm ci --no-audit --no-fund
cd "$ROOT/backend" && .venv/bin/python -m uvicorn app.main:app --port 8000 & API=$!
cd "$ROOT/frontend" && npm run dev & WEB=$!
trap 'kill $API $WEB 2>/dev/null' EXIT INT TERM
echo "OptiStock AI: open http://localhost:3000 and click 'Try the demo workspace' (Ctrl+C to stop)"
wait
