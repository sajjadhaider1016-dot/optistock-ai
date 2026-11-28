# OptiStock AI — one-command local start (Windows PowerShell)
#   powershell -ExecutionPolicy Bypass -File .\start.ps1
# First run installs everything (a few minutes); later runs start in seconds.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "Missing $cmd. $hint" -ForegroundColor Red; exit 1 }
}
Need python "Install Python 3.11+ from https://www.python.org/downloads/"
Need npm "Install Node.js 20+ from https://nodejs.org/"

$py = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host "Creating Python environment..." -ForegroundColor Cyan
  python -m venv (Join-Path $backend ".venv")
}
Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
& $py -m pip install -q --disable-pip-version-check -r (Join-Path $backend "requirements.txt")
Push-Location $backend; & $py -m alembic upgrade head; Pop-Location

if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
  Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
  Push-Location $frontend; npm ci --no-audit --no-fund; Pop-Location
}

Write-Host "Starting API on http://localhost:8000 and app on http://localhost:3000 ..." -ForegroundColor Green
$api = Start-Process -PassThru -WorkingDirectory $backend -FilePath $py -ArgumentList "-m", "uvicorn", "app.main:app", "--port", "8000"
$web = Start-Process -PassThru -WorkingDirectory $frontend -FilePath "npm.cmd" -ArgumentList "run", "dev"
Start-Sleep -Seconds 8
Start-Process "http://localhost:3000"
Write-Host "Running. Open http://localhost:3000 and click 'Try the demo workspace'. Press Enter here to stop." -ForegroundColor Green
[void](Read-Host)
Stop-Process -Id $api.Id, $web.Id -Force -ErrorAction SilentlyContinue
