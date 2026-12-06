# Changelog

All notable changes to GlucoGuard AI are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). GlucoGuard AI is a research
prototype, not a clinical diagnosis tool.

## [Unreleased]

## [1.0.0] - 2026-12-06

First release. It covers project phases 01–12. Each phase was reviewed and merged as its own
pull request (#1–#13). Results are in reports/evaluation/final_evaluation_report.md and
documentation/final_report.md; decisions are in the decisions log in CLAUDE.md.

### Added

- **Phase 01 – Foundation.**
  - Project structure.
  - Shared utilities: config loader, seeding, logging, paths.
  - Python 3.11 environment with a pinned lock file.
  - pre-commit (black, ruff) and the project context file.
- **Phase 02 – Datasets.**
  - Download scripts with committed checksums for:
    - NHANES (1999-2004, 2011-2018, 2021-2023);
    - the NHANES public-use Linked Mortality Files;
    - UCI Diabetes 130-US Hospitals;
    - the Pima Indians Diabetes data.
  - Dataset cards and data dictionary.
  - Module B data-source decision.
- **Phase 03 – Data engineering.**
  - NHANES analysis tables.
  - Module A labels (HbA1c-only primary labels; HbA1c-or-FPG kept for sensitivity analysis).
  - Module B complication labels and Module C 30-day readmission label.
  - Leakage-safe preprocessing.
  - Test splits: the 2021-2023 cycle for Module A, the 2017-2018 cycle for Module B, and a
    split grouped by `patient_nbr` for Module C.
  - Split manifests with SHA-256 hashes.
- **Phase 04 – Module A, early detection.**
  - Logistic regression, random forest, XGBoost and LightGBM candidates.
  - Selection, calibration and thresholds by pre-registered rules on TRAIN and VALIDATION only.
  - Individual and batch predictor with `not_applicable` and `insufficient_data` statuses.
  - The "Consider an HbA1c or fasting glucose test" prompt.
- **Phase 05 – Module B, complication associations.**
  - Kidney, cardiovascular, eye and neuropathy models.
  - `kidney_reduced` (without BUN and uric acid) as the primary kidney model.
  - No-BP variants.
  - An exploratory Cox model for cardiovascular death.
- **Phase 06 – Module C, 30-day readmission.**
  - Five candidates, selected with patient-grouped cross-validation (random forest selected).
  - Sigmoid calibration.
  - Sensitivity and capacity operating points.
  - Three presentation tiers.
- **Phase 07 – Evaluation.**
  - One locked evaluation on the independent test sets (`reports/evaluation/TEST_RUN.json`)
    under a plan committed beforehand.
  - Bootstrap CIs, calibration and decision curves.
  - Subgroups, all-candidate tables, the kidney full vs reduced comparison, the BP-method
    check and the Pima sanity check.
- **Phase 08 – Explainable AI.**
  - Global SHAP and permutation importance.
  - Patient-level explanations (direction and share, display groups, values not provided).
  - Explanation schema 1.1.
- **Phase 09 – Backend API.**
  - FastAPI service with individual, combined A+B+C and CSV/XLSX batch endpoints.
  - Model registry with hash checks.
  - PostgreSQL (Neon) or SQLite persistence; privacy defaults (no stored inputs, results TTL).
  - Generated OpenAPI examples.
- **Phase 10 – Frontend.**
  - React + TypeScript dashboard: assessment form, combined report with explanations, batch
    upload and results, and model evaluation pages.
  - CSV, XLSX and print/PDF export.
  - No patient data in browser storage.
- **Phase 11 – Integration and testing.**
  - Fresh-clone test tier with synthetic fixture models.
  - Golden regression files.
  - Security hardening: rate limiting, upload checks, security headers, CSP.
  - Accessibility fixes (axe-core).
  - Wording checks.
  - GitHub Actions CI and `scripts/ci_local.*`.
- **Phase 12 – Deployment and documentation.**
  - Docker image serving the API and the built frontend from one origin; non-root user;
    gunicorn with one uvicorn worker.
  - The image fetches the model bundle from the GitHub release at start and verifies every
    hash (`scripts/fetch_models.py`, `configs/release.yaml`).
  - Deterministic model bundle (`scripts/package_models.py`).
  - `docker-compose.yml` with PostgreSQL, a one-off migration and optional pgAdmin.
  - Public demo notice on every page, the form, the batch upload, printed reports and batch
    downloads (`PUBLIC_DEMO`).
  - Deployment smoke test (`scripts/smoke_test_deploy.py`) and a CI job that builds the image
    and smoke-tests it.
  - Hugging Face Spaces configuration and deployment guide (Render and Railway as alternatives).
  - Runtime measurement with the real models (`scripts/measure_runtime.py`).
  - Report-number checker run in CI (`scripts/check_report_numbers.py`).
  - README, final report, demo guide, user guide, licences and citation file.

### Fixed

- Stored hashes of committed text files are line-ending independent (`sha256_text`), and
  `.gitattributes` enforces LF.
- The evaluation dashboard index records the completed test run.
- The reproducibility check compares selected models strictly and non-selected candidates
  within a stated tolerance. A scratch rebuild no longer hard-links files it writes. The
  rebuild scripts read and write under `GLUCOGUARD_ROOT`.
- Batch workers start with `spawn` on every platform.
- Module C batch explanations no longer start one worker process per CPU (`EXPLAIN_WORKERS`).
- Rate limiting keys clients correctly behind a proxy (`TRUSTED_PROXY_HOPS`).

[Unreleased]: https://github.com/rusiru-242/glucoguard-ai/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/rusiru-242/glucoguard-ai/releases/tag/v1.0.0
