# GlucoGuard AI – Platform Architecture

> Research prototype. Not a clinical diagnosis tool.

## 1. Overview

```
 ┌──────────────────────────────────────────────────────────────────────────┐
 │                               DATA LAYER                                 │
 │  datasets/early_detection   datasets/complications   datasets/readmission│
 │  (NHANES, Pima)             (TBD – Phase 02)         (UCI 130-US)        │
 │        raw ─► interim ─► processed       (scripts/ download + checksums) │
 └───────────┬─────────────────────┬─────────────────────┬──────────────────┘
             │                     │                     │
             ▼                     ▼                     ▼
 ┌───────────────────┐ ┌───────────────────────┐ ┌───────────────────────┐
 │ Module A          │ │ Module B              │ │ Module C              │
 │ Early Detection   │ │ Complication Intel.   │ │ Hospital Outcome      │
 │ preprocessing     │ │ kidney │ cardiovasc.  │ │ preprocessing         │
 │ training          │ │ neuro  │ eye          │ │ training              │
 │ prediction        │ │ (one model each)      │ │ prediction            │
 └─────────┬─────────┘ └───────────┬───────────┘ └───────────┬───────────┘
           └───────────────────────┼─────────────────────────┘
                                   ▼
 ┌──────────────────────────────────────────────────────────────────────────┐
 │                               SHARED                                     │
 │  evaluation (metrics, calibration, comparison on independent test sets)  │
 │  explainability (SHAP global + patient-level)                            │
 │  utilities (config, seeds, logging, paths)                               │
 └──────────────────────────────────┬───────────────────────────────────────┘
                                    ▼
 ┌──────────────────────────────────────────────────────────────────────────┐
 │                         BACKEND – FastAPI                                │
 │  individual + batch endpoints per module · combined A+B+C report         │
 │  Pydantic v2 validation · SQLAlchemy (PostgreSQL / SQLite for dev)       │
 └──────────────────────────────────┬───────────────────────────────────────┘
                                    ▼  JSON over HTTP
 ┌──────────────────────────────────────────────────────────────────────────┐
 │                   FRONTEND – React + TypeScript (Vite)                   │
 │  patient forms · CSV/Excel upload · results & explanations · disclaimer  │
 └──────────────────────────────────────────────────────────────────────────┘
```

## 2. Data layer

- One folder per module under `datasets/`, each with `raw/`, `interim/` and `processed/` stages.
- `raw/` holds files exactly as downloaded and is never committed; download scripts and checksums
  in `scripts/` make the data reproducible.
- `processed/` holds model-ready tables produced by module preprocessing code.
- Test splits are created once and never used for training, tuning or feature selection.
  - Module A: train/validate on some NHANES cycles, test on a held-out cycle.
  - Module C: split by `patient_nbr` (group split) so no patient appears in more than one split.

## 3. Prediction modules

Each module is independent: its own eligibility rules, features, preprocessing, models and saved
artifacts. All preprocessing (imputers, scalers, encoders) is fit on the training split only.

| Module | Target | Candidate models |
|---|---|---|
| A – Early Detection | Lower-risk / elevated-risk screening | Logistic Regression, Random Forest, XGBoost |
| B – Complication Intelligence | Kidney, cardiovascular, neurological, eye risk | XGBoost, LightGBM, survival analysis |
| C – Hospital Outcome | 30-day readmission (`readmitted == "<30"`) | Random Forest, XGBoost, CatBoost |

Leakage guard: if a label is derived from HbA1c, fasting glucose or diagnosis questions, those
variables are excluded from the model inputs.

Each module's prediction interface returns either a prediction (score, risk band, explanation)
or an explicit status of `not_applicable` (patient not eligible) or `insufficient_data`
(required fields missing).

## 4. Shared layer

- **evaluation** – common metrics, calibration and model comparison; writes results to
  `reports/`. Documentation quotes numbers only from these files.
- **explainability** – SHAP global feature importance and per-patient explanations.
- **utilities** – YAML config loading, random-seed control, logging and project paths.

## 5. Model artifacts and reproducibility

- Every experiment is driven by a YAML file in `configs/` with a fixed random seed.
- Trained models are saved to `models/` together with metadata: feature list, version, training
  data hash and evaluation metrics. Model binaries are git-ignored.

## 6. Backend (FastAPI)

- **Individual mode:** one patient record in, one result per module out.
- **Batch mode:** CSV/Excel upload (1,000–10,000+ rows), validated row by row; results returned
  as a downloadable file.
- **Combined report:** runs Modules A, B and C for a patient and merges the results, including
  any `not_applicable` / `insufficient_data` statuses.
- Pydantic v2 schemas for request/response validation; SQLAlchemy for persistence.

## 7. Frontend (React + TypeScript)

- Forms for individual prediction per module, file upload for batch mode, result and explanation
  views.
- The research-prototype disclaimer is shown on every screen.

## 8. Quality and testing

- pytest for Python code, Vitest for the frontend.
- ruff, black, mypy (gradual) and pre-commit hooks.
