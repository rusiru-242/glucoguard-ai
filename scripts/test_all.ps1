# Full local test suite (Phase 11), Windows PowerShell version of scripts/test_all.sh.
# Every pytest tier (fresh-clone, requires_models, requires_data, slow), frontend lint / format /
# types / Vitest / build, and Playwright e2e (smoke, accessibility, CSP) against the built app.
#
#   .\scripts\test_all.ps1                 # everything
#   $env:SKIP_E2E = "1"; .\scripts\test_all.ps1
#   $env:E2E_CHANNEL = "msedge"; .\scripts\test_all.ps1   # installed Edge for Playwright
#
# Tests run on SQLite only; e2e starts its own API on dedicated ports (8765 / 5190).
# Without the real models or processed data, the tiers that need them are skipped (not failed).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }

function Invoke-Step([string]$Name, [scriptblock]$Block) {
    Write-Host "`n== $Name ==" -ForegroundColor Cyan
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "step failed: $Name (exit $LASTEXITCODE)" }
}

Invoke-Step "ruff" { & $Py -m ruff check . }
Invoke-Step "black" { & $Py -m black --check . }
Invoke-Step "mypy" { & $Py -m mypy }
Invoke-Step "pytest (all tiers, with coverage)" { & $Py -m pytest --cov --cov-report=term }
Invoke-Step "frontend metadata contract" { & $Py scripts/export_frontend_meta.py --check }

Set-Location (Join-Path $Root "frontend")
Invoke-Step "npm ci" { npm ci --no-audit --no-fund }
Invoke-Step "eslint" { npm run lint }
Invoke-Step "prettier" { npm run format:check }
Invoke-Step "tsc" { npm run typecheck }
Invoke-Step "vitest" { npm test }
Invoke-Step "build" { npm run build }
if (-not $env:SKIP_E2E) {
    Invoke-Step "playwright (smoke, a11y, CSP)" { npx playwright test }
}
Set-Location $Root
Write-Host "`nAll checks passed." -ForegroundColor Green
