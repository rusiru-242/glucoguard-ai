<#
.SYNOPSIS
Run the CI workflow (.github/workflows/ci.yml) locally, in a FRESH clone.

.DESCRIPTION
    powershell -File scripts/ci_local.ps1 [-Ref REV] [-Jobs backend,frontend,contract,security] [-Keep]

CI sees only what is committed (no datasets, no trained models, no .env, no node_modules, no
venv) and checks it out with LF line endings. A run in the working tree can pass on files CI
never gets, or on CRLF bytes CI never sees: that is how PR #12 passed locally and failed on main.

- Clones REV (default HEAD; committed changes only) into a temp folder with core.autocrlf=false,
  so text files have LF endings as on ubuntu-latest.
- Builds a venv from requirements-lock.txt with the CI Python (PYTHON_VERSION in ci.yml, via
  the `py` launcher) and warns if the local Node major differs from NODE_VERSION.
- Runs every step of the chosen jobs with CI's commands and environment (DATABASE_URL=sqlite://,
  DATABASE_URL_DIRECT empty), continues after a failure, prints PASS / FAIL / SKIP per step and
  exits 1 if any step failed.

gitleaks runs only if `gitleaks` is on PATH (CI downloads 8.30.1); otherwise it is reported as
SKIP, never PASS. Nothing here touches the real database or the working tree.
Same steps as scripts/ci_local.sh. Research prototype - not a clinical diagnosis tool.
#>
param(
    [string]$Ref = "HEAD",
    [string[]]$Jobs = @("backend", "frontend", "contract", "security"),
    [switch]$Keep
)
$ErrorActionPreference = "Continue"
$Jobs = $Jobs | ForEach-Object { $_ -split "," } | Where-Object { $_ }

$src = (git -C (Join-Path $PSScriptRoot "..") rev-parse --show-toplevel).Trim()
$wf = Get-Content (Join-Path $src ".github/workflows/ci.yml")
function Get-CiEnv([string]$name) {
    $line = $wf | Where-Object { $_ -match "^  ${name}: `"(.*)`"" } | Select-Object -First 1
    if ($line -match "^  ${name}: `"(.*)`"") { return $Matches[1] }
    return $null
}
$pyVer = Get-CiEnv "PYTHON_VERSION"
$nodeVer = Get-CiEnv "NODE_VERSION"

if (git -C $src status --porcelain --untracked-files=no) {
    Write-Warning "uncommitted changes are NOT tested (CI sees only commits)."
}
$commit = (git -C $src rev-parse --verify "$Ref^{commit}")
if ($LASTEXITCODE -ne 0) { exit 2 }

$work = Join-Path ([IO.Path]::GetTempPath()) ("glucoguard-ci." + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $work | Out-Null
$repo = Join-Path $work "repo"
Write-Host "commit $commit -> $work"
git -c core.autocrlf=false clone --quiet --no-local $src $repo
if ($LASTEXITCODE -ne 0) { exit 2 }
Push-Location $repo
$results = New-Object System.Collections.Generic.List[string]
$failed = $false
try {
    git -c core.autocrlf=false checkout --quiet --detach $commit
    if ($LASTEXITCODE -ne 0) { exit 2 }
    git config core.autocrlf false

    # --- toolchain --------------------------------------------------------------------------
    py "-$pyVer" -m venv .venv
    if ($LASTEXITCODE -ne 0) { Write-Error "Python $pyVer not found (py launcher)"; exit 2 }
    $py = Join-Path $repo ".venv\Scripts\python.exe"
    $env:PATH = (Join-Path $repo ".venv\Scripts") + [IO.Path]::PathSeparator + $env:PATH
    $nodeMajor = $null
    try { $nodeMajor = ((node --version) -replace '^v(\d+).*', '$1') } catch { }
    if ($nodeMajor -ne $nodeVer) { Write-Warning "Node $nodeMajor locally, CI uses $nodeVer." }
    $env:DATABASE_URL = "sqlite://"
    $env:DATABASE_URL_DIRECT = ""

    function Invoke-Step([string]$job, [string]$name, [string]$dir, [scriptblock]$cmd) {
        Write-Host "`n=== [$job] $name"
        Push-Location (Join-Path $repo $dir)
        try {
            $global:LASTEXITCODE = 0
            & $cmd
            $ok = ($LASTEXITCODE -eq 0) -and $?
        } catch { Write-Host $_; $ok = $false }
        finally { Pop-Location }
        if ($ok) { $results.Add("PASS  [$job] $name") }
        else { $results.Add("FAIL  [$job] $name"); $script:failed = $true }
    }
    function Test-Job([string]$name) { return $Jobs -contains $name }

    if ((Test-Job backend) -or (Test-Job contract) -or (Test-Job security)) {
        Invoke-Step setup "pip install -r requirements-lock.txt" "." {
            & $py -m pip install --quiet --disable-pip-version-check -r requirements-lock.txt }
    }
    if ((Test-Job frontend) -or (Test-Job contract)) {
        Invoke-Step setup "npm ci" "frontend" { npm ci --no-fund --no-audit }
    }

    if (Test-Job backend) {
        Invoke-Step backend "Ruff" "." { ruff check . }
        Invoke-Step backend "Black" "." { black --check . }
        Invoke-Step backend "Mypy" "." { mypy }
        Invoke-Step backend "Report numbers" "." { & $py scripts/check_report_numbers.py }
        Invoke-Step backend "Pytest (fresh-clone tier) with coverage" "." {
            pytest -m "not requires_models and not requires_data" --cov --cov-report=term --cov-report=xml }
        if (Test-Path .coverage) {
            Write-Host "Line coverage: $(coverage report --format=total)% (floor 85%, pyproject.toml)"
        }
    }

    if (Test-Job frontend) {
        Invoke-Step frontend "ESLint" "frontend" { npm run lint }
        Invoke-Step frontend "Prettier" "frontend" { npm run format:check }
        Invoke-Step frontend "TypeScript" "frontend" { npm run typecheck }
        Invoke-Step frontend "Vitest" "frontend" { npm test }
        Invoke-Step frontend "Build" "frontend" { npm run build }
    }

    if (Test-Job contract) {
        Invoke-Step contract "Frontend metadata up to date" "." { & $py scripts/export_frontend_meta.py --check }
        Invoke-Step contract "Required fields up to date" "." { & $py scripts/build_required_fields.py --check }
        Invoke-Step contract "Generated API types up to date" "frontend" {
            npm run gen:api
            if ($LASTEXITCODE -eq 0) { git diff --exit-code -- src/api/schema.d.ts }
        }
    }

    if (Test-Job security) {
        if (Get-Command gitleaks -ErrorAction SilentlyContinue) {
            Invoke-Step security "Gitleaks (full history)" "." { gitleaks git . --redact --no-banner --exit-code 1 }
        } else {
            $results.Add("SKIP  [security] Gitleaks (full history) (gitleaks not on PATH)")
        }
        Invoke-Step security "pip-audit (pinned lock file)" "." {
            & $py -m pip install --quiet "pip-audit==2.10.1"
            if ($LASTEXITCODE -eq 0) {
                pip-audit -r requirements-lock.txt --no-deps --disable-pip --progress-spinner off
            }
        }
        Invoke-Step security "npm audit (high and critical)" "frontend" { npm audit --audit-level=high }
    }
} finally {
    Pop-Location
    Write-Host "`n=== summary ($commit)"
    $results | ForEach-Object { Write-Host $_ }
    if ($Keep) { Write-Host "kept: $work" }
    else { Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }
}
if ($failed) { exit 1 }
exit 0
