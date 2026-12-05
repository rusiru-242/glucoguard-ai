# GlucoGuard AI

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

No results yet. Model performance will be reported here only from files produced by the
evaluation pipeline (Phase 07). NHANES is cross-sectional survey data and cannot validate future
risk; reported metrics must not be interpreted as diagnostic accuracy.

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
mypy shared
pytest
```

## Roadmap

- [x] Phase 01 – Project Foundation
- [x] Phase 02 – Dataset Acquisition
- [ ] Phase 03 – Data Engineering
- [ ] Phase 04 – Module A: Early Detection & Risk Screening
- [ ] Phase 05 – Module B: Complication Risk
- [ ] Phase 06 – Module C: 30-Day Readmission
- [ ] Phase 07 – Model Evaluation
- [ ] Phase 08 – Explainable AI
- [ ] Phase 09 – Backend API
- [ ] Phase 10 – Frontend Dashboard
- [ ] Phase 11 – Integration & Testing
- [ ] Phase 12 – Deployment & Documentation

## Disclaimer

This software is provided for research and educational purposes only. It does not provide medical
advice, diagnosis or treatment, and its outputs must not replace professional clinical judgement.
