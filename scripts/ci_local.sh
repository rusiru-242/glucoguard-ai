#!/usr/bin/env bash
# Run the CI workflow (.github/workflows/ci.yml) locally, in a FRESH clone.
#
#   bash scripts/ci_local.sh [--ref REV] [--jobs backend,frontend,contract,security] [--keep]
#
# Why a fresh clone: CI sees only what is committed (no datasets, no trained models, no .env,
# no node_modules, no venv) and checks it out with LF line endings. A run in the working tree
# can pass on files that CI never gets, or on CRLF bytes CI never sees. That is how PR #12
# passed locally and failed on main (hashes of CRLF text files).
#
# What it does:
#   - clones REV (default HEAD; committed changes only) into a temp folder with
#     core.autocrlf=false, so text files have LF endings as on ubuntu-latest;
#   - builds a Python venv from requirements-lock.txt with the CI Python version
#     (PYTHON_VERSION in ci.yml) and warns if the local Node major differs from NODE_VERSION;
#   - runs every step of the chosen jobs with the same commands and environment
#     (DATABASE_URL=sqlite://, DATABASE_URL_DIRECT empty), continuing after a failure so you
#     see all of them, then prints a PASS / FAIL / SKIP table. Exit 1 if any step failed.
#
# gitleaks runs only if a `gitleaks` binary is on PATH (CI downloads 8.30.1); otherwise the step
# is reported as SKIP, never as PASS. Nothing here touches the real database or the working tree.
# Research prototype - not a clinical diagnosis tool.
set -uo pipefail

REF=HEAD
JOBS="backend,frontend,contract,security"
KEEP=0
while [ $# -gt 0 ]; do
  case "$1" in
    --ref) REF="$2"; shift 2 ;;
    --jobs) JOBS="$2"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

SRC="$(git -C "$(dirname "$0")/.." rev-parse --show-toplevel)"
WF="$SRC/.github/workflows/ci.yml"
ci_env() { sed -n "s/^  $1: \"\(.*\)\"/\1/p" "$WF" | head -1; }
PY_VER="$(ci_env PYTHON_VERSION)"
NODE_VER="$(ci_env NODE_VERSION)"

if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
  echo "WARNING: uncommitted changes are NOT tested (CI sees only commits)." >&2
fi
COMMIT="$(git -C "$SRC" rev-parse --verify "$REF^{commit}")" || exit 2

WORK="$(mktemp -d "${TMPDIR:-/tmp}/glucoguard-ci.XXXXXX")"
cleanup() { if [ "$KEEP" = 1 ]; then echo "kept: $WORK"; else rm -rf "$WORK"; fi; }
trap cleanup EXIT
echo "commit $COMMIT -> $WORK"
git -c core.autocrlf=false clone --quiet --no-local "$SRC" "$WORK/repo" || exit 2
cd "$WORK/repo" || exit 2
git -c core.autocrlf=false checkout --quiet --detach "$COMMIT" || exit 2
git config core.autocrlf false

# --- toolchain ------------------------------------------------------------------------------
if command -v py >/dev/null 2>&1; then PY_CMD=(py "-$PY_VER"); else PY_CMD=("python$PY_VER"); fi
"${PY_CMD[@]}" -m venv .venv || { echo "Python $PY_VER not found" >&2; exit 2; }
if [ -x .venv/Scripts/python.exe ]; then
  PY="$PWD/.venv/Scripts/python.exe"; export PATH="$PWD/.venv/Scripts:$PATH"
else
  PY="$PWD/.venv/bin/python"; export PATH="$PWD/.venv/bin:$PATH"
fi
node_major="$(node --version 2>/dev/null | sed 's/^v\([0-9]*\).*/\1/')"
if [ "$node_major" != "$NODE_VER" ]; then
  echo "WARNING: Node ${node_major:-missing} locally, CI uses $NODE_VER." >&2
fi
export DATABASE_URL="sqlite://" DATABASE_URL_DIRECT=""

RESULTS=()
FAILED=0
step() {  # step JOB NAME DIR COMMAND...
  local job="$1" name="$2" dir="$3"; shift 3
  echo; echo "=== [$job] $name"
  if (cd "$dir" && "$@"); then RESULTS+=("PASS  [$job] $name")
  else RESULTS+=("FAIL  [$job] $name"); FAILED=1; fi
}
skip() { RESULTS+=("SKIP  [$1] $2 ($3)"); }
want() { case ",$JOBS," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }

if want backend || want contract || want security; then
  step setup "pip install -r requirements-lock.txt" . \
    "$PY" -m pip install --quiet --disable-pip-version-check -r requirements-lock.txt
fi
if want frontend || want contract; then
  step setup "npm ci" frontend npm ci --no-fund --no-audit
fi

if want backend; then
  step backend "Ruff" . ruff check .
  step backend "Black" . black --check .
  step backend "Mypy" . mypy
  step backend "Report numbers" . "$PY" scripts/check_report_numbers.py
  step backend "Pytest (fresh-clone tier) with coverage" . \
    pytest -m "not requires_models and not requires_data" --cov --cov-report=term --cov-report=xml
  [ -f .coverage ] && echo "Line coverage: $(coverage report --format=total)% (floor 85%, pyproject.toml)"
fi

if want frontend; then
  step frontend "ESLint" frontend npm run lint
  step frontend "Prettier" frontend npm run format:check
  step frontend "TypeScript" frontend npm run typecheck
  step frontend "Vitest" frontend npm test
  step frontend "Build" frontend npm run build
fi

if want contract; then
  step contract "Frontend metadata up to date" . "$PY" scripts/export_frontend_meta.py --check
  step contract "Required fields up to date" . "$PY" scripts/build_required_fields.py --check
  step contract "Generated API types up to date" frontend \
    sh -c 'npm run gen:api && git diff --exit-code -- src/api/schema.d.ts'
fi

if want security; then
  if command -v gitleaks >/dev/null 2>&1; then
    step security "Gitleaks (full history)" . gitleaks git . --redact --no-banner --exit-code 1
  else
    skip security "Gitleaks (full history)" "gitleaks not on PATH"
  fi
  step security "pip-audit (pinned lock file)" . sh -c \
    '"$0" -m pip install --quiet "pip-audit==2.10.1" && pip-audit -r requirements-lock.txt --no-deps --disable-pip --progress-spinner off' "$PY"
  step security "npm audit (high and critical)" frontend npm audit --audit-level=high
fi

echo; echo "=== summary ($COMMIT)"
printf '%s\n' "${RESULTS[@]}"
exit "$FAILED"
