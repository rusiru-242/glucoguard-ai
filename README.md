# GlucoGuard AI

[![CI](https://github.com/rusiru-242/glucoguard-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/rusiru-242/glucoguard-ai/actions/workflows/ci.yml)

> **⚠️ Research prototype — not a medical device.**
> GlucoGuard AI is an academic research prototype for AI/ML decision support in diabetes care.
> It is **not** a clinical diagnosis tool, has not been clinically validated, and must not be used
> to make diagnostic or treatment decisions. Always consult a qualified healthcare professional.

## Overview

GlucoGuard AI explores how machine learning can support diabetes care across three stages of the
patient journey — **Detect → Protect → Predict** — using three independent prediction engines
built on public datasets, with explainable (SHAP-based) outputs.

## Modules

| Module | Population | Prediction target | Data source |
|---|---|---|---|
| **A – Early Detection** | Adults with no diagnosed diabetes | Lower-risk vs elevated-risk screening | CDC NHANES (held-out cycle for testing); Pima Indians as an external check |
| **B – Complication Intelligence** | Patients with diagnosed diabetes | Kidney, cardiovascular, neurological and eye complication risk (one model each) | NHANES complication indicators + NHANES public-use Linked Mortality Files ([decision](documentation/datasets/module_b_dataset_decision.md)) |
| **C – Hospital Outcome** | Hospitalised diabetes patients at discharge | 30-day readmission | UCI Diabetes 130-US Hospitals |

A combined A + B + C report can be produced per patient. When a patient is not eligible for a
module, or required fields are missing, that module returns `not_applicable` or
`insufficient_data` instead of a guessed prediction.

## Prediction modes

1. **Individual** — enter a single patient's data in a form and receive a prediction with an
   explanation.
2. **Batch** — upload a CSV or Excel file (designed for 1,000–10,000+ rows) and download results.

## Results

Headline results on the held-out test data (Phase 07, evaluated once after every model, threshold
and analysis plan was fixed). ROC-AUC with 95% bootstrap confidence intervals, copied from
[reports/evaluation/dashboard/index.json](reports/evaluation/dashboard/index.json):

| Module | Model (primary) | Test set | Test ROC-AUC (95% CI) |
|---|---|---|---|
| A – Early detection | `elevated_risk` (HbA1c ≥ 5.7 %), logistic regression | NHANES 2021–2023 | 0.770 (0.756–0.784) |
| B – Kidney | `kidney_reduced` (no BUN / uric acid), logistic regression | NHANES 2017–2018 | 0.746 (0.711–0.781) |
| B – Cardiovascular | `cardiovascular`, logistic regression | NHANES 2017–2018 | 0.712 (0.677–0.750) |
| B – Eye | `eye` (retinopathy), logistic regression | NHANES 2017–2018 | 0.666 (0.617–0.710) |
| B – Neuropathy | `neuropathy`, logistic regression | NHANES 1999–2004, random 20 % | 0.664 (0.584–0.743) |
| C – Readmission | `readmit_30d` (< 30 days), random forest | UCI, patient-grouped 15 % | 0.669 (0.653–0.686) |

- The reduced kidney model is the kidney headline: the full model (0.801) uses BUN, itself a
  kidney-function marker, and is research-only.
- Neuropathy is the only model flagged for a validation-to-test drop (validation 0.759, which was
  already well above its cross-validation mean).
- Subgroup gaps, calibration, operating points, the Module A lab-test prompt model and every
  pre-registered candidate are in the
  [final evaluation report](reports/evaluation/final_evaluation_report.md) and on the frontend's
  Model performance page.

NHANES is cross-sectional survey data: Module A and B results describe associations at the survey
visit and cannot validate future risk. None of these figures is diagnostic accuracy.

## Repository layout

```
datasets/        raw / interim / processed data per module (raw & interim git-ignored)
modules/         Module A, B, C code (preprocessing, training, prediction)
shared/          evaluation, explainability, utilities
configs/         YAML experiment configs
models/          saved model artifacts (binaries git-ignored)
reports/         generated metrics and figures
notebooks/       exploration only
scripts/         download / train / evaluate entry points
backend/         FastAPI service
frontend/        React + TypeScript (Vite) dashboard
tests/           pytest suite
documentation/   architecture and project docs
```

See [documentation/architecture.md](documentation/architecture.md) for the platform architecture.

## Setup

Requires **Python 3.11**.

**Windows (PowerShell)**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
copy .env.example .env
pre-commit install
```

**macOS / Linux**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
cp .env.example .env
pre-commit install
```

**Download the datasets** (about 190 MB; idempotent, raw data stays git-ignored)

```bash
python scripts/download_all.py
```

See [documentation/datasets/](documentation/datasets/README.md) for dataset cards, terms of use
and the data dictionary.

**Checks**

```bash
ruff check .
black --check .
mypy
pytest                                              # all tiers available on this machine
pytest -m "not requires_models and not requires_data" --cov   # what CI runs (fresh clone)
scripts/test_all.sh        # or scripts/test_all.ps1 (PowerShell): everything, incl. Vitest and Playwright
```

Test tiers: tests marked `requires_models` / `requires_data` need the git-ignored trained models
or processed datasets and skip without them; everything else runs on a fresh clone using the
committed synthetic fixture models in `tests/fixtures/models/` (their numbers mean nothing).
`slow` marks the 10,000-row batch test. CI (`.github/workflows/ci.yml`) runs lint, types, the
fresh-clone tier with a coverage floor of 85 %, the frontend checks and build, gitleaks,
pip-audit, `npm audit` and the generated-contract checks. Security notes:
[documentation/security.md](documentation/security.md).

## Running the API

The FastAPI backend (Phase 09) wraps the three predictors; it adds no model logic. Settings come
from environment variables or `.env` (see `.env.example`).

```bash
python scripts/run_api.py              # http://127.0.0.1:8000, auto-reload in development
python scripts/run_api.py --no-reload  # as in deployment
```

- Interactive docs: <http://127.0.0.1:8000/api/v1/docs>
- Readiness: `GET /api/v1/ready` returns 200 with model versions once every model is loaded and
  its hash verified (startup fails if one is missing, unless `FAIL_FAST=false`).
- Database: SQLite (`DATABASE_URL=sqlite:///./glucoguard.db`) by default; PostgreSQL (Neon)
  as described in [Database (Neon)](#database-neon). Migrations run at startup
  (`AUTO_MIGRATE=true`) or with `alembic -c backend/alembic.ini upgrade head`.
- The trained models (`models/`) and the processed TRAIN splits (explanation backgrounds) must be
  present.

Endpoints, batch rules and errors: [documentation/api/](documentation/api/README.md). Privacy and
retention: [documentation/api/privacy.md](documentation/api/privacy.md). Latency on the
development machine: `python scripts/measure_api_latency.py` (writes `reports/api/latency.json`).

## Running the frontend

The React + TypeScript dashboard (Phase 10) calls the API above; it has no model logic. With the
API running:

```bash
cd frontend
npm install
npm run dev            # http://localhost:5180
```

- `VITE_API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) points it at the API; copy
  `frontend/.env.example` to `frontend/.env.local` to change it. `VITE_*` values are public: never
  put a secret there, and leave the API's `API_KEY` unset for browser use.
- `npm run gen:api` regenerates the TypeScript API types from `frontend/openapi.json`;
  `npm run gen:meta` re-exports that file and the form metadata from the backend.
- Patient data stays in browser memory only (no localStorage / sessionStorage / cookies).
- Tests: `npm test` (Vitest), `npm run e2e` (Playwright against the real API on SQLite).

Details: [frontend/README.md](frontend/README.md). Screenshots:
[documentation/screenshots/](documentation/screenshots/).

## Database (Neon)

The API can store predictions, batch jobs and the audit log in a
[Neon](https://neon.tech) PostgreSQL database. Neon gives two connection strings for the same
database. Put both in `.env` (never commit, print or log them):

| Variable | Neon URL | Used by | Why |
|---|---|---|---|
| `DATABASE_URL` | **Pooled** (host contains `-pooler`) | API and batch job workers | Goes through Neon's PgBouncer, so many short-lived app connections share a few server connections. |
| `DATABASE_URL_DIRECT` | **Direct** (no `-pooler`) | Alembic migrations (CLI and `AUTO_MIGRATE` at startup) | Schema changes need a real session: the pooler runs in transaction mode, which does not keep session state (locks, `SET`) between transactions. |

If `DATABASE_URL_DIRECT` is empty, migrations use `DATABASE_URL`.

- Paste the URLs as Neon shows them (`postgresql://...?sslmode=require&channel_binding=require`).
  The scheme is switched to SQLAlchemy's psycopg 3 driver (`postgresql+psycopg://`); the query
  parameters are kept.
- Pooled (`-pooler`) connections turn off psycopg's server-side prepared statements
  (`prepare_threshold=None`), as PgBouncer transaction mode requires.
- Each process keeps a small pool (`DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=3`) with `pool_pre_ping`
  and a 300 s recycle, because Neon suspends idle computes and closes their connections.
- Check the connection: `python scripts/check_db.py` (pooled) or `--direct`. It prints the
  dialect, server version, Alembic revision and `OK`, never the URL.
- Apply migrations: `alembic -c backend/alembic.ini upgrade head`.
- Tests never touch Neon: `tests/conftest.py` forces SQLite and blocks every PostgreSQL
  connection.

## Roadmap

- [x] Phase 01 – Project Foundation
- [x] Phase 02 – Dataset Acquisition
- [x] Phase 03 – Data Engineering
- [x] Phase 04 – Module A: Early Detection & Risk Screening
- [x] Phase 05 – Module B: Complication Risk
- [x] Phase 06 – Module C: 30-Day Readmission
- [x] Phase 07 – Model Evaluation
- [x] Phase 08 – Explainable AI
- [x] Phase 09 – Backend API
- [x] Phase 10 – Frontend Dashboard
- [ ] Phase 11 – Integration & Testing
- [ ] Phase 12 – Deployment & Documentation

## Disclaimer

This software is provided for research and educational purposes only. It does not provide medical
advice, diagnosis or treatment, and its outputs must not replace professional clinical judgement.
