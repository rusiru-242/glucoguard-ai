#!/usr/bin/env bash
# Full local test suite (Phase 11): every pytest tier (fresh-clone, requires_models,
# requires_data, slow), frontend lint / format / types / Vitest / build, and Playwright e2e
# (smoke, accessibility, CSP) against the built app.
#
#   scripts/test_all.sh            # everything
#   SKIP_E2E=1 scripts/test_all.sh # no browser tests
#   E2E_CHANNEL=msedge scripts/test_all.sh  # use an installed Edge / Chrome for Playwright
#
# Tests run on SQLite only; e2e starts its own API on dedicated ports (8765 / 5190).
# Without the real models or processed data, the tiers that need them are skipped (not failed).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe
else PY=python; fi

step() { printf '\n== %s ==\n' "$1"; }

step "ruff";   "$PY" -m ruff check .
step "black";  "$PY" -m black --check .
step "mypy";   "$PY" -m mypy
step "pytest (all tiers, with coverage)"
"$PY" -m pytest --cov --cov-report=term
step "frontend metadata contract"; "$PY" scripts/export_frontend_meta.py --check

cd frontend
step "npm ci";     npm ci --no-audit --no-fund
step "eslint";     npm run lint
step "prettier";   npm run format:check
step "tsc";        npm run typecheck
step "vitest";     npm test
step "build";      npm run build
if [ -z "${SKIP_E2E:-}" ]; then
  step "playwright (smoke, a11y, CSP)"; npx playwright test
fi
printf '\nAll checks passed.\n'
