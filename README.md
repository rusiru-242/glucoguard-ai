# GlucoGuard AI

[![CI](https://github.com/rusiru-242/glucoguard-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/rusiru-242/glucoguard-ai/actions/workflows/ci.yml)

> **⚠️ Research prototype — not a medical device.**
> GlucoGuard AI is an academic research prototype for AI/ML decision support in diabetes care.
> It is **not** a clinical diagnosis tool, has not been clinically validated, and must not be used
> to make diagnostic or treatment decisions. Always consult a qualified healthcare professional.

## Live demo

<!-- numbers: off -->
| Part | URL |
|---|---|
| Web app (Vercel) | *`https://<project>.vercel.app` — added after deployment* |
| API (Render) | *`https://<service>.onrender.com/api/v1/docs` — added after deployment* |

The public demo is for **fictional data only: do not enter real patient information.** It runs on
free plans: after 15 minutes without visitors the API sleeps, and the first visit then shows
"Waking up the server" for up to about a minute. Batch files are limited to 1,000 rows there
(`GET /api/v1/limits`). How it is deployed:
[documentation/deployment_render_vercel.md](documentation/deployment_render_vercel.md) (Render +
Vercel + Neon); other targets in [documentation/deployment.md](documentation/deployment.md).

### Demo login

Signing in is required to access the GlucoGuard AI web app (no email verification needed):

| Field | Demo value |
|---|---|
| Username | `Rusiru` |
| Password | `Rusiru@123` |

## Overview

GlucoGuard AI explores how machine learning can support diabetes care at three stages:
**Detect → Protect → Predict**. It uses three independent prediction engines built on public
data, and each estimate comes with an explanation (SHAP).

| Module | Population | Output | Data |
|---|---|---|---|
| **A – Early detection** | Adults without diagnosed diabetes | Risk of a raised HbA1c, plus the prompt "Consider an HbA1c or fasting glucose test" | CDC NHANES (later cycle held out for testing); Pima Indians as a sanity check |
| **B – Complication associations** | Adults with diagnosed diabetes | Kidney, cardiovascular, eye and neuropathy indicators (one model each) | NHANES and the public-use Linked Mortality Files ([decision](documentation/datasets/module_b_dataset_decision.md)) |
| **C – Hospital outcome** | Diabetes inpatients at discharge | 30-day readmission risk | UCI Diabetes 130-US Hospitals |

- **Combined report.** One request can return a single A + B + C report for a patient.
- **Explicit statuses.** A module that cannot score a patient returns `not_applicable` or
  `insufficient_data` instead of a guess.
- **Two modes.** Individual (a form) and batch (CSV / Excel, 1,000–10,000+ rows).

## Screenshots

Fictional example patients only (demo_data/super_cases.json). Light theme by default, with a
dark theme; the layout adapts to phones, tablets and desktops.

![Home page](documentation/screenshots/01-home.png)

| Assessment form | Combined report | Report (dark theme) |
|---|---|---|
| ![Assessment form](documentation/screenshots/02-assess.png) | ![Combined report](documentation/screenshots/03-report-light.png) | ![Combined report in the dark theme](documentation/screenshots/04-report-dark.png) |

| Batch results | Model performance | Methods & limitations |
|---|---|---|
| ![Batch results](documentation/screenshots/06-batch.png) | ![Model performance](documentation/screenshots/08-models.png) | ![Methods and limitations](documentation/screenshots/10-about.png) |

| Phone: navigation menu | Phone: report at a glance | Phone: assessment form | Tablet: home |
|---|---|---|---|
| ![Phone navigation menu](documentation/screenshots/13-home-mobile-menu.png) | ![Phone report cards](documentation/screenshots/14-report-mobile.png) | ![Phone assessment form](documentation/screenshots/12-assess-mobile.png) | ![Tablet home page](documentation/screenshots/15-home-tablet.png) |

Printed A4 reports of P1–P5: [documentation/sample_reports/](documentation/sample_reports/).
All screenshots: [documentation/screenshots/](documentation/screenshots/) (refresh with
`SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts` in `frontend/`).

## Results

These are results on the held-out test data. The test sets were evaluated once (Phase 07),
after every model, threshold and the analysis plan had been fixed. ROC-AUC is shown with 95%
bootstrap confidence intervals.

<!-- numbers: reports/evaluation/final_evaluation_report.md -->
| Module | Model (primary) | Test set | Test ROC-AUC (95% CI) |
|---|---|---|---|
| A – Early detection | `elevated_risk` (HbA1c ≥ 5.7 %), logistic regression | NHANES 2021–2023 | 0.770 (0.756–0.784) |
| B – Kidney | `kidney_reduced` (no BUN / uric acid), logistic regression | NHANES 2017–2018 | 0.746 (0.711–0.781) |
| B – Cardiovascular | `cardiovascular`, logistic regression | NHANES 2017–2018 | 0.712 (0.677–0.750) |
| B – Eye | `eye` (retinopathy), logistic regression | NHANES 2017–2018 | 0.666 (0.617–0.710) |
| B – Neuropathy | `neuropathy`, logistic regression | NHANES 1999–2004, held-out split | 0.664 (0.584–0.743) |
| C – Readmission | `readmit_30d` (< 30 days), random forest | UCI, patient-grouped split | 0.669 (0.653–0.686) |

- **Kidney.** The reduced model is the kidney headline. The full model (0.801) uses BUN, which
  is itself a kidney-function marker, so it is research-only.
- **Neuropathy.** It is the only model flagged for a drop from validation to test. Its
  validation score (0.759) was already well above its cross-validation mean.
- **Module A lab-test prompt.** Its model scores 0.826 (0.797–0.852).
- **Calibration.** Observed/expected stays between 0.92 and 1.09 for all models.
<!-- numbers: off -->

Details are in the [final report](documentation/final_report.md) and the
[final evaluation report](reports/evaluation/final_evaluation_report.md), and on the frontend's
Model performance page. They cover operating points, calibration, decision curves, subgroup
gaps and every pre-registered candidate. NHANES is cross-sectional survey data, so the Module A
and B results describe associations at the survey visit and cannot validate future risk. None
of these figures is diagnostic accuracy.

## Architecture

```mermaid
flowchart LR
  subgraph Pipeline["Offline pipeline"]
    D[Public data\nNHANES, UCI] --> B[Build datasets\n+ split manifests]
    B --> T[Train, calibrate,\nthresholds]
    T --> E[Locked test\nevaluation]
    T --> X[SHAP\nexplanations]
    T --> R[Release bundle\nzip + SHA-256]
  end
  subgraph Image["Docker image (one origin)"]
    F[Fetch + verify\nmodels] --> API[FastAPI\n/api/v1]
    API --> UI[React app\n/]
    API --> DB[(PostgreSQL\nor SQLite)]
  end
  R --> F
  E --> API
  X --> API
```

More detail: [documentation/architecture.md](documentation/architecture.md) and
[documentation/deployment.md](documentation/deployment.md).

## Quick start

**Run the container** (Docker; serves the API and the app on <http://127.0.0.1:7860>):

```bash
python scripts/package_models.py      # needs the trained models in models/ (or use the release)
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" >> .env
echo "MODELS_RELEASE_URL=file:///bundle/glucoguard-models-v1.0.0.zip" >> .env
docker compose up --build
python scripts/smoke_test_deploy.py http://127.0.0.1:7860 --wait-ready 300
```

**Develop locally** (Python 3.11, Node 22):

```bash
python3.11 -m venv .venv && source .venv/bin/activate     # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pip install -e . --no-deps
cp .env.example .env                                      # SQLite by default
python scripts/run_api.py                                 # http://127.0.0.1:8000/api/v1/docs
cd frontend && npm ci && npm run dev                      # http://localhost:5180
```

The models are trained from public data ([reproduce](#reproduce)) or downloaded from the
release (`python scripts/fetch_models.py`). Usage: [documentation/user_guide.md](documentation/user_guide.md).

## Reproduce

[documentation/reproduce.md](documentation/reproduce.md) covers every step from a fresh clone:
download, build, train, explain, verify and run. `scripts/verify_reproducibility.py` rebuilds
the datasets and retrains one selected model per module in a scratch copy. In its committed
run the manifests were identical and the model files byte-identical.

**Checks**

```bash
ruff check . && black --check . && mypy
pytest -m "not requires_models and not requires_data"    # what CI runs on a fresh clone
pytest                                                    # every tier available locally
scripts/test_all.sh            # or scripts/test_all.ps1: also Vitest and Playwright + axe
scripts/ci_local.sh            # or scripts/ci_local.ps1: the CI jobs in a fresh LF clone
python scripts/check_report_numbers.py                    # README and final report vs result files
```

- **Test tiers.** Tests marked `requires_models` / `requires_data` need the git-ignored trained
  models or processed datasets, and skip without them. Everything else runs on a fresh clone
  with the committed synthetic fixture models in `tests/fixtures/models/` (their numbers mean
  nothing).
- **CI.** `.github/workflows/ci.yml` runs:
  - lint, types and the fresh-clone tier with an 85 % coverage floor;
  - the frontend checks and build;
  - gitleaks, pip-audit and npm audit;
  - the generated-contract checks and the report-number check;
  - a container job that builds the image and smoke-tests it.

## Repository structure

```
datasets/        download manifests and split manifests (data itself is git-ignored)
modules/         Module A, B, C: preprocessing, training, prediction
shared/          evaluation, explainability, utilities (incl. the model bundle)
configs/         YAML configs: cohorts, pre-registered training rules, evaluation plan, release
models/          model metadata and SHAP background records (binaries come from the release)
reports/         generated cohort, validation, evaluation, XAI, API and runtime reports
scripts/         download / build / train / evaluate / explain / package / deploy entry points
backend/         FastAPI service (no model logic)
frontend/        React + TypeScript (Vite) dashboard
deploy/          container entrypoint, Hugging Face Space files, CI compose override
tests/           pytest suite (unit, API, integration, golden)
documentation/   final report, guides, API, datasets, security, testing
```

## Database

SQLite works out of the box. The API can also store predictions, batch jobs and the audit log
in PostgreSQL ([Neon](https://neon.tech)), using two URLs in `.env` (never commit, print or log
them):

| Variable | Neon URL | Used by |
|---|---|---|
| `DATABASE_URL` | pooled (host contains `-pooler`) | API and batch workers |
| `DATABASE_URL_DIRECT` | direct | Alembic migrations (`alembic -c backend/alembic.ini upgrade head`) |

- **Check.** `python scripts/check_db.py` checks the connection and never prints the URL.
- **Tests.** They never touch Neon.
- **Docker.** The compose stack always uses its own local PostgreSQL.

## Limitations

- **Cross-sectional labels.** NHANES labels describe the survey visit. Modules A and B give
  associations, not forecasts. A single HbA1c is not a diagnosis.
- **Validation scope.** The test sets are a later cycle of the same survey (A, B) or held-out
  patients of the same 1999-2008 hospital database (C). This is not external validation in
  another health system. Neuropathy uses 1999-2004 data only.
- **Measurement changes.** The blood-pressure method changed between the training and test
  cycles. The HbA1c instrument changed during the 2021–2023 cycle.
- **Subgroups.** Discrimination is lower for older adults and in some race/ethnicity groups.
- **Module C data.** Module C uses ICD-9-era data. ICD-10 inputs are mapped approximately.

The full list is in section 9 of the [final report](documentation/final_report.md).

## Disclaimer

This software is provided for research and educational purposes only. It does not provide medical
advice, diagnosis or treatment, and its outputs must not replace professional clinical judgement.

## Citation

Cite the software with [CITATION.cff](CITATION.cff) (GitHub: "Cite this repository"). Cite the
datasets as listed in [DATA_LICENSES.md](DATA_LICENSES.md).

## Licence

Code and documentation: [MIT](LICENSE). The datasets are not part of this repository, and each
keeps its publisher's terms ([DATA_LICENSES.md](DATA_LICENSES.md)):

- NCHS data use restrictions for NHANES and the linked mortality files;
- CC BY 4.0 for the UCI data.

## Acknowledgements

The data come from the US National Center for Health Statistics (NHANES and the Linked
Mortality Files), the UCI Machine Learning Repository and the contributors of the Diabetes
130-US Hospitals dataset (Clore, Cios, DeShazo and Strack), and the National Institute of
Diabetes and Digestive and Kidney Diseases (Pima data). Built with scikit-learn, XGBoost,
LightGBM, CatBoost, lifelines, SHAP, FastAPI, React and Vite.
