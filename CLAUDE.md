# GlucoGuard AI – Project Context for Claude Code

## What this project is
GlucoGuard AI is a **research-prototype** AI/ML decision-support platform for diabetes.
It is NOT a clinical diagnosis tool. Every UI screen, report and README must say so.

Three independent prediction engines (Detect → Protect → Predict):

| Module | Population | Target | Dataset | Candidate models |
|---|---|---|---|---|
| A – Early Detection | Adults with no diagnosed diabetes | Lower-risk / Elevated-risk screening | CDC NHANES (train/val on some cycles, test on a held-out cycle); Pima Indians as external check | Logistic Regression, Random Forest, XGBoost |
| B – Complication Intelligence | Diagnosed diabetes patients | Kidney, cardiovascular, neurological, eye complication risk (one model per complication) | Longitudinal clinical data – TO BE DECIDED in Phase 02 | XGBoost, LightGBM, survival analysis |
| C – Hospital Outcome | Hospitalised diabetes patients at discharge | 30-day readmission (`readmitted == "<30"` vs everything else) | UCI Diabetes 130-US Hospitals | Random Forest, XGBoost, CatBoost |

Two prediction modes for every module: **Individual** (form) and **Batch** (CSV/Excel, 1,000–10,000+ rows).
A combined A+B+C report is produced per patient. If a module lacks its required fields or the patient
is not eligible, it returns `not_applicable` or `insufficient_data` – never a guessed prediction.

## Non-negotiable research rules
1. **No data leakage.** If a label is derived from HbA1c / fasting glucose / diagnosis questions, those
   variables must NOT be model inputs. Fit all preprocessing (imputers, scalers, encoders) on the
   training split only. For UCI, split by `patient_nbr` (group split), not by row.
2. **Independent test sets.** Test data is never touched during training, tuning or feature selection.
3. **Never fabricate numbers.** Do not invent metrics, dataset sizes, or results in code, docs or UI.
   Metrics in docs come only from files written by the evaluation pipeline.
4. **No clinical claims.** Do not describe performance as diagnostic accuracy. NHANES is cross-sectional
   survey data; it cannot validate future risk.
5. **Reproducibility.** Fixed random seeds, config files for every experiment, saved model + metadata
   (features, version, training data hash, metrics).
6. **Raw data is not committed.** `datasets/**/raw/` and large files are git-ignored; download scripts
   and checksums are committed instead.

## Tech stack
- Python 3.11, pandas, numpy, scikit-learn, xgboost, lightgbm, catboost, lifelines, shap, plotly
- Backend: FastAPI + Pydantic v2, SQLAlchemy, PostgreSQL (SQLite allowed for local dev)
- Frontend: React + TypeScript (Vite)
- Tests: pytest (backend/ML), Vitest (frontend)
- Quality: ruff, black, mypy (gradual), pre-commit

## Folder structure (target)
```
GlucoGuard-AI/
├── datasets/
│   ├── early_detection/{raw,interim,processed}/
│   ├── complications/{raw,interim,processed}/
│   └── readmission/{raw,interim,processed}/
├── modules/
│   ├── early_detection/{preprocessing,training,prediction}/
│   ├── complication_intelligence/{kidney,cardiovascular,neurological,eye}/
│   └── hospital_outcome/{preprocessing,training,prediction}/
├── shared/{evaluation,explainability,utilities}/
├── configs/            # YAML experiment configs
├── models/             # saved artifacts (git-ignored except metadata)
├── reports/            # generated metrics/figures
├── notebooks/          # exploration only; logic lives in modules/
├── scripts/            # download / train / evaluate entry points
├── backend/
├── frontend/
├── tests/
├── documentation/
├── requirements.txt / pyproject.toml
└── README.md
```

## How we work
- One phase at a time. Do not start the next phase until the current one is reviewed.
- At the start of a phase: read this file, inspect the repo, propose a short plan, then build.
- At the end of a phase: run tests/lint, update the Phase Tracker below, summarise what changed,
  and make a commit like `phase-01: project foundation`.
- Do not delete existing files without asking.
- Keep notebooks for exploration; reusable code goes into `modules/` or `shared/` with tests.

## Git workflow
- One branch per phase: `phase-01-foundation`, `phase-02-datasets`, ... Merge to `main` via PR when the phase is reviewed.
- Small, focused commits using Conventional Commits: `type(scope): summary`
  - types: `feat`, `fix`, `chore`, `docs`, `test`, `refactor`, `data`, `ci`
  - scopes: `repo`, `env`, `shared`, `data`, `module-a`, `module-b`, `module-c`, `eval`, `xai`, `api`, `ui`, `deploy`
- Run ruff + pytest before every commit. Never commit raw datasets, `.env`, or model binaries.
- Do not push until the user confirms.

### Planned commits per phase
**Phase 01 – Foundation**
1. `chore(repo): add CLAUDE.md project context`
2. `chore(repo): create project folder structure`
3. `chore(env): add pyproject, requirements and .gitignore`
4. `chore(env): add pre-commit config and .env.example`
5. `feat(shared): add config loader, seed, logging and paths utilities`
6. `test(shared): add unit tests for shared utilities`
7. `docs(repo): add README skeleton and architecture overview`

**Phase 02 – Datasets**
1. `feat(data): add NHANES download script with checksums`
2. `feat(data): add UCI diabetes 130-US hospitals download script`
3. `feat(data): add Pima Indians external dataset loader`
4. `docs(data): document Module B dataset options and decision`
5. `docs(data): add data dictionary and dataset cards`

**Phase 03 – Data Engineering**
1. `feat(data): merge NHANES components into analysis table`
2. `feat(data): define Module A screening label from lab criteria`
3. `feat(data): add UCI cleaning and 30-day readmission label`
4. `feat(shared): add leakage-safe preprocessing pipelines`
5. `feat(data): add patient-grouped train/val/test splits`
6. `test(data): add leakage and split integrity tests`

**Phase 04 – Module A**
1. `feat(module-a): add feature set excluding label-generating variables`
2. `feat(module-a): add logistic regression baseline`
3. `feat(module-a): add random forest and XGBoost training`
4. `feat(module-a): add risk categorisation thresholds`
5. `feat(module-a): add individual and batch predictor`
6. `test(module-a): add training and prediction tests`

**Phase 05 – Module B**
1. `feat(module-b): add shared complication pipeline`
2. `feat(module-b): add kidney complication model`
3. `feat(module-b): add cardiovascular complication model`
4. `feat(module-b): add neurological complication model`
5. `feat(module-b): add eye complication model`
6. `feat(module-b): add survival analysis variant`
7. `test(module-b): add complication model tests`

**Phase 06 – Module C**
1. `feat(module-c): add readmission feature engineering`
2. `feat(module-c): add random forest, XGBoost and CatBoost training`
3. `feat(module-c): handle class imbalance`
4. `feat(module-c): add individual and batch predictor`
5. `test(module-c): add readmission model tests`

**Phase 07 – Evaluation**
1. `feat(eval): add metrics suite (accuracy, precision, recall, F1, ROC-AUC, PR-AUC)`
2. `feat(eval): add confusion matrix and FP/FN analysis`
3. `feat(eval): add calibration curves and Brier score`
4. `feat(eval): add cross-validation and model comparison report`
5. `feat(eval): add external validation on held-out NHANES cycle and Pima`
6. `docs(eval): add generated evaluation report`

**Phase 08 – Explainable AI**
1. `feat(xai): add global SHAP importance per module`
2. `feat(xai): add patient-level SHAP explanations`
3. `feat(xai): add plain-language explanation formatter`
4. `test(xai): add explanation tests`

**Phase 09 – Backend API**
1. `feat(api): scaffold FastAPI app and config`
2. `feat(api): add Pydantic schemas for modules A, B, C`
3. `feat(api): add individual prediction endpoints`
4. `feat(api): add CSV/Excel batch prediction endpoint`
5. `feat(api): add combined A+B+C report endpoint`
6. `feat(api): add PostgreSQL persistence for predictions`
7. `test(api): add endpoint tests`

**Phase 10 – Frontend**
1. `feat(ui): scaffold React + TypeScript app`
2. `feat(ui): add individual patient form`
3. `feat(ui): add CSV/Excel upload and batch results table`
4. `feat(ui): add combined report view with SHAP charts`
5. `feat(ui): add evaluation and model comparison dashboard`
6. `feat(ui): add CSV/Excel/PDF export`

**Phase 11 – Integration & Testing**
1. `test(api): add end-to-end A+B+C integration tests`
2. `feat(api): add input validation, file size limits and rate limiting`
3. `fix: resolve integration issues`
4. `ci: add GitHub Actions for lint and tests`

**Phase 12 – Deployment & Docs**
1. `chore(deploy): add Dockerfiles and docker-compose`
2. `chore(deploy): add deployment configuration`
3. `docs(repo): complete README with setup, usage and limitations`
4. `docs(repo): add final report and demo guide`

## Phase Tracker
- [x] Phase 01 – Project Foundation (repo inspection, architecture, folders, environment)
- [x] Phase 02 – Dataset Acquisition (NHANES, complication datasets, UCI readmission)
- [x] Phase 03 – Data Engineering (cleaning, missing values, feature engineering)
- [x] Phase 04 – Module A: Early Detection & Risk Screening
- [x] Phase 05 – Module B: Complication Risk (kidney, CV, neuro, eye)
- [x] Phase 06 – Module C: 30-Day Readmission
- [x] Phase 07 – Model Evaluation (independent test, metrics, calibration, comparison)
- [x] Phase 08 – Explainable AI (SHAP global + patient-level)
- [x] Phase 09 – Backend API (FastAPI individual + batch endpoints)
- [x] Phase 10 – Frontend Dashboard (React forms, CSV/Excel upload, results)
- [x] Phase 11 – Integration & Testing (A+B+C report, integration tests, security, validation)
- [x] Phase 12 – Deployment & Documentation (deploy, README, final report, demo)

## Decisions log
(Append dated decisions here, e.g. dataset chosen for Module B, label definitions, thresholds.)
- **2026-12-05 – Module B data source.** Use NHANES cross-sectional complication indicators
  (2011-2018: kidney ACR/eGFR/KIQ, self-reported CVD, retinopathy; 1999-2004 LEXPN for
  neuropathy, optional) plus NHANES public-use Linked Mortality Files (follow-up to 2019-12-31)
  for CV survival. MIMIC-IV, ACCORD (BioLINCC) and UK Biobank are future work (credentialed
  access). Cross-sectional outputs are associations, not predictions of future complications.
  See documentation/datasets/module_b_dataset_decision.md.
- **2026-12-05 – Module A cohort and labels (configs/module_a.yaml).** *(Label definition superseded
  by the HbA1c-only entry below; cohort unchanged.)* NHANES 2011-2018 + 2021-2023,
  age >= 20, not pregnant, DIQ010 answered and not "yes", no insulin (DIQ050) or pills (DIQ070),
  HbA1c measured. `elevated_risk` = HbA1c >= 5.7 % or FPG >= 100 mg/dL; `undiagnosed_diabetes` =
  HbA1c >= 6.5 % or FPG >= 126 mg/dL. FPG exists only in the fasting subsample, so label
  sensitivity is higher there (reported, not corrected). Test = 2021-2023 cycle only; train/val =
  stratified 80/20 of 2011-2018, seed 42.
- **2026-12-05 – Module A excluded inputs.** Triglycerides and LDL are excluded: they exist only
  in the fasting subsample, so their missingness reveals FPG-criterion eligibility (leakage).
  `ltpa_weekly` and `on_chol_meds` are excluded because the 2021-2023 questionnaire redesign
  shifts them sharply (0.50 -> 0.77 and 0.14 -> 0.22); both stay in Module B (2011-2018 only).
  eGFR, glucose, insulin, HbA1c and every DIQ/DID variable are forbidden, enforced in code and tests.
- **2026-12-05 – Module B cohorts (configs/module_b.yaml).** Adults with diagnosed diabetes
  (DIQ010 == 1). Kidney = ACR >= 30 mg/g or eGFR (CKD-EPI 2021, race-free) < 60, negative only when
  both are measured; CVD = any MCQ160B-F "yes", negative only when all five are answered;
  retinopathy = DIQ080; neuropathy (1999-2004 LEXPN) = >= 1 insensate monofilament site on either
  foot, negative only when both feet are tested, stratified 64/16/20 split. CV survival: LMF
  eligible, event = cardiovascular death (UCOD_LEADING 1 or 5), other deaths censored, prior CVD
  allowed as the feature `cvd_history`. Cross-sectional labels are associations, not forecasts.
- **2026-12-05 – Module C cohort (configs/module_c.yaml).** Encounters discharged to death or
  hospice (discharge_disposition_id 11, 13, 14, 19, 20, 21; checked against IDS_mapping.csv at
  build time) are excluded. All encounters are kept (`first_encounter_only: false`), and the
  70/15/15 split groups by `patient_nbr` with an overlap assertion. `weight` is dropped (mostly
  missing); missing payer, specialty and race become the category "Missing".
- **2026-12-05 – Module A primary labels are HbA1c-only.** `elevated_risk` = HbA1c >= 5.7 % and
  `undiagnosed_diabetes` = HbA1c >= 6.5 % for every participant, so the definition no longer
  depends on fasting-subsample membership. The HbA1c-or-FPG versions are kept as
  `elevated_risk_fpg` / `undiagnosed_diabetes_fpg`, defined only for the fasting subsample
  (missing elsewhere), for sensitivity analysis only. Splits stay stratified by `elevated_risk`.
- **2026-12-05 – CV-death survival is exploratory.** `cardiovascular_survival` has
  `status: exploratory` in configs/module_b.yaml: few cardiovascular deaths, and the 2017-2018
  test cycle has the shortest follow-up. It is not used for model selection or performance claims.
- **2026-12-05 – Raw Pima CSV untracked.** `datasets/early_detection/external/pima/diabetes.csv`
  was removed from the index (kept on disk, history not rewritten: small public dataset, no
  secrets). A test now fails if git tracks any file under raw/, interim/, external/ or processed/.
- **2026-12-05 – Module A test set untouched in Phase 04.** Training, tuning, calibration,
  weighting and thresholds use TRAIN + VALIDATION only. `load_split("test")` raises, any table
  containing the 2021-2023 cycle is rejected, and split files must match their SPLITS.json hash
  (tested). The test cycle is evaluated once, in Phase 07.
- **2026-12-05 – Module A model selection (configs/module_a_training.yaml).** Candidates: logistic
  regression (scaled, L2, balanced), random forest, XGBoost, LightGBM, each tuned with
  RandomizedSearchCV (25 candidates, stratified 5-fold CV on TRAIN, seed 42; class weights /
  scale_pos_weight, no resampling). Selection = highest CV mean of the primary metric (ROC-AUC
  for `elevated_risk`, PR-AUC for `undiagnosed_diabetes`); models within 0.005 count as tied and
  the simplest wins. Result: **logistic regression for both labels** (XGBoost CV ROC-AUC 0.7855
  vs 0.7838; LightGBM CV PR-AUC 0.1165 vs 0.1129, both inside one CV SD). Tree models gained
  nothing on validation but overfit more (in-sample gaps in reports/module_a/validation_report.md).
- **2026-12-05 – Module A survey weights.** WTMEC2YR-weighted refits of the selected models did
  not improve the survey-weighted validation primary metric by >= 0.005 (ROC-AUC -0.0002,
  PR-AUC -0.0039), so the **unweighted** models are kept. Both weighted and unweighted
  validation metrics are reported.
- **2026-12-05 – Module A calibration and thresholds.** Calibrator fitted on out-of-fold TRAIN
  probabilities; method by lowest CV Brier on TRAIN: isotonic for both labels (sigmoid within
  0.0001, so effectively tied; isotonic ties cost 0.0005 / 0.0021 validation ROC-AUC).
  Thresholds chosen on VALIDATION as the highest calibrated probability with sensitivity >= 0.80:
  `elevated_risk` 0.3045, `undiagnosed_diabetes` 0.0325 (the latter sets the
  `possible_undiagnosed_diabetes` flag). Thresholds live in models/module_a/<label>/metadata.json.
- **2026-12-05 – Module A predictor.** Statuses: `ok`, `not_applicable` (age < 20, pregnant,
  diagnosed or on diabetes medication), `insufficient_data` (missing age, sex, BMI-or-waist or
  systolic BP), `invalid` (batch row failing the schema). Ages above 80 are scored as 80 (NHANES
  top-code). Derived features reuse the Phase 03 code; a test checks predictor output equals
  scoring the stored training features.
- **2026-12-05 – Module A: keep logistic regression for both labels.** XGBoost / LightGBM had
  slightly higher validation PR-AUC for `undiagnosed_diabetes` (0.1321 / 0.1301 vs 0.1215), but the
  selection rule (CV mean on TRAIN, 0.005 tie tolerance, simplest model wins) was fixed in
  config before any results were seen. Changing it after seeing validation numbers would be
  selection on validation noise, so the rule and the choice stand. Phase 07 reports **all four
  candidates** on the 2021-2023 test cycle, not just the selected models.
- **2026-12-05 – Module A secondary output is a lab-test suggestion.** `possible_undiagnosed_diabetes`
  is renamed `recommend_lab_test`, shown as "Consider an HbA1c or fasting glucose test"
  (configured in configs/module_a_training.yaml, read from metadata). It is a prompt to test, not
  a diabetes prediction: on validation the flag has PPV 0.083, NPV 0.987 and flags 38.5 % of the
  sample (27.2 % survey-weighted). These figures are stored in the model metadata.
- **2026-12-05 – Module A limitations are part of the report.** reports/module_a/validation_report.md
  carries a generated "Limitations and fairness" section (Mexican American gap, worst calibration
  bin 0.065, age-80 top-code, BP-method shift, optimistic validation thresholds, 5.9 %
  insufficient_data). These must be re-checked on the test cycle in Phase 07.
- **2026-12-05 – Module B rules pre-registered before training (configs/module_b.yaml `modelling`).**
  Primary metric ROC-AUC (PR-AUC reported); candidates LR (L2, balanced), LightGBM, XGBoost (no RF),
  early stopping on an inner split of each training fold; repeated stratified 5-fold x 3 on TRAIN,
  15 random candidates. Tie rule: within 1 CV SD of the best, simplest wins (LR < LightGBM <
  XGBoost). Note: 1 SD of fold scores is wider than the usual 1 SE rule, so it favours LR; kept
  as pre-registered. Calibration: lowest CV Brier on TRAIN, sigmoid if the difference < 0.001.
  Threshold: highest calibrated probability with validation sensitivity >= 0.80. Feature budget:
  train positives / 10, counted before one-hot. Automatic concern flags (0.05 gaps) are reporting
  only.
- **2026-12-05 – Module B features.** `bp_method` excluded: constant in train/val (2011-2016 are all
  auscultatory; the 2017-2018 test cycle is all oscillometric), so the BP-method shift must be
  checked on test in Phase 07. BUN (LBXSBU) added to the kidney table. Neuropathy (1999-2004) has
  no lipids, smoking or BPQ, so it has its own 11-feature list, RIDRETH1 race (the predictor maps
  `nh_asian` -> `other_multi`) and an age top-code of 85 (80 elsewhere); the predictor caps age at
  each model's training top-code (`age_top_code` in metadata).
- **2026-12-05 – Module B model selection (validation, n = 1,000 bootstrap CIs).** Logistic regression
  for all four (tied with the boosted models under the 1-SD rule, or best outright for eye and
  neuropathy); sigmoid calibration for all four. Kidney ROC-AUC 0.801 (0.758-0.841), threshold
  0.3147; cardiovascular 0.739 (0.692-0.788), 0.2194; eye 0.637 (0.571-0.697), 0.1445;
  neuropathy 0.759 (0.683-0.829), 0.2905. Eye (98) and neuropathy (55) have < 100 validation
  positives: wide CIs. Neuropathy validation ROC-AUC is well above its CV mean (0.668): small
  validation set, not a sign of a better model. See reports/module_b/validation_report.md.
- **2026-12-05 – Kidney BUN / uric-acid sensitivity.** Dropping LBXSBU and LBXSUA lowers validation
  ROC-AUC by 0.048 (paired bootstrap 95% CI 0.016-0.076) and CV ROC-AUC by 0.060. Both stay in the
  model as pre-registered, but BUN is itself a kidney-function marker, so part of this gain is
  measurement of kidney function rather than prediction from risk factors. Phase 07 reports the
  reduced model on test alongside the full one.
- **2026-12-05 – CV-mortality Cox model (exploratory).** 10 predictors, ridge penalizer 0.01 (5-fold CV
  C-index on TRAIN); 110 train / 28 validation cardiovascular deaths; validation C-index 0.791
  (0.714-0.867); no Schoenfeld violations at alpha 0.05; the lowest predicted-risk tertile had no
  deaths by 5 years. Metadata `exploratory: true`; the predictor returns it only with
  `include_exploratory=True`. Its joblib bytes differ between runs (lifelines stores a fit
  timestamp); coefficients and metrics are identical.
- **2026-12-05 – Module B predictor.** Overall status `not_applicable` (not diagnosed, or age < 20),
  `ok` (at least one complication scored), `insufficient_data` (none scorable) or `invalid` (batch
  row fails the schema); each complication has its own status from the `core_fields` in its
  metadata, so a missing HbA1c blocks kidney, eye and neuropathy but not cardiovascular. Duration
  comes from `age_at_diagnosis` or `diabetes_duration_years`. Checked once on the real validation
  splits: friendly-schema predictions equal scoring the stored features for all four models (a
  unit test covers the same on synthetic data). Two neuropathy validation rows have recorded DBP
  < 30 mmHg and are rejected by the schema, as in Module A.
- **2026-12-05 – Module B Phase 07 reporting pre-registered (before any test evaluation).** The kidney
  model is reported on the 2017-2018 test cycle both with and without BUN (LBXSBU) and uric acid
  (LBXSUA). The reduced model (`kidney_reduced`, same pre-registered selection, calibration and
  threshold rules, own metadata in models/module_b/kidney_reduced/) is the **primary** result for
  any kidney claim, because BUN is itself a kidney-function marker; the full model is secondary.
  The eye model is a weak signal (validation ROC-AUC 0.637) and is described as such. The
  `bp_method` shift (2011-2016 auscultatory vs 2017-2018 oscillometric) must be checked on the test
  cycle (BP distributions and performance by method).
- **2026-12-05 – Module C rules pre-registered (configs/module_c_training.yaml) before training.**
  Label `readmit_30d`; ROC-AUC primary (PR-AUC, Brier reported); StratifiedGroupKFold 5 folds on
  `patient_nbr` over TRAIN, 12 random candidates; tie rule = within 1 SE (SD / sqrt(5)) of the best
  CV mean, simplest wins (LR < RF < LightGBM < XGBoost < CatBoost); calibration isotonic vs sigmoid
  by grouped CV Brier, sigmoid if < 0.001 apart; operating points on VALIDATION: primary = highest
  threshold with sensitivity >= 0.80, capacity = top 20 % of predicted risk. Class weights /
  scale_pos_weight only, no resampling. Test split refused in code and tests.
- **2026-12-05 – Boosted models early-stop on AUC, not log-loss.** With class weights, log-loss
  early stopping stopped LightGBM after one tree (XGBoost ran to the cap). Module C stops on AUC on an
  inner patient-grouped split. Module B's LightGBM candidates have the same issue (few trees for
  cardiovascular, eye, neuropathy); not changed, since LR was selected for all four, but its
  LightGBM CV numbers understate the model. Revisit only with a new pre-registration.
- **2026-12-05 – Module C bootstrap resamples patients.** Validation CIs (1,000 draws) and paired
  differences use a patient cluster bootstrap (`groups=` in shared/evaluation/metrics.py).
- **2026-12-05 – Module C model selection.** Random forest, by the pre-registered 1-SE rule: CV ROC-AUC
  LR 0.6615, RF 0.6704, LightGBM 0.6721, XGBoost 0.6723 (best, SE 0.0023), CatBoost 0.6704.
  Sigmoid calibration (CV Brier difference 0.00002). Validation ROC-AUC 0.671 (0.655-0.685),
  PR-AUC 0.228 (0.205-0.253), Brier 0.0983, max calibration-bin error 0.034. Noted, not acted on:
  RF has the largest overfitting gap (in-sample 0.754 vs CV 0.670) and the lowest validation ROC-AUC
  of the tree models (boosted 0.677-0.679, all CIs overlapping). Phase 07 reports all five
  candidates on test. See reports/module_c/validation_report.md.
- **2026-12-05 – Module C operating points (validation).** Primary threshold 0.0806: sensitivity 0.800,
  specificity 0.392, PPV 0.148, flags 63.0 % of encounters (lift 1.27), so it is a weak
  discriminator at this sensitivity. Capacity threshold 0.1604 (top 20 %): sensitivity 0.388, PPV
  0.226, lift 1.94. Both are stored in metadata; the predictor returns risk_category from the
  primary point and `in_top_20_percent` from the capacity point.
- **2026-12-05 – Module C sensitivity analyses (validation, reporting only).** First encounter per
  patient only: val ROC-AUC difference (full - variant) 0.0029 (-0.0008 to 0.0066), PR-AUC 0.0172
  (0.0012 to 0.0336); on first encounters only 0.0008 (-0.0036 to 0.0050). Dropping payer_code and
  medical_specialty: ROC-AUC 0.0018 (-0.0004 to 0.0040). Neither changes the selection.
  Subgroups flagged: age [80-90) ROC-AUC 0.618 (299 positives), [90-100) 0.525 (57 positives).
- **2026-12-05 – Module C predictor.** IDS ID or description for admission type, discharge and source;
  payer and specialty must be training categories (an unseen value such as "Dentistry" is invalid);
  diagnoses as ICD-9, group, or ICD-10 mapped at chapter level (an approximation: the model was
  trained on ICD-9 groups; noted in the output). `not_applicable` for death / hospice discharge
  (IDs 11, 13, 14, 19, 20, 21 or matching descriptions); `insufficient_data` when age, admission
  type, discharge disposition, time_in_hospital, number_inpatient, num_medications or diag_1 is
  missing. The batch reader keeps "None" (lab not done) and "NULL" (IDS description) as text.
  Checked once on the real validation split: all 14,906 scorable rows match scoring the stored
  features within 4-decimal rounding (3 rows invalid: "Dentistry"; 2 insufficient: no diag_1).
- **2026-12-05 – Module C three risk tiers (presentation only).** Decided after seeing VALIDATION
  results and before any test evaluation; the model, calibration and both pre-registered
  thresholds are unchanged. p < primary (0.0806) -> "Lower risk"; primary <= p < capacity (0.1604)
  -> "Elevated risk"; p >= capacity (top 20 %) -> "High risk". `in_top_20_percent` is kept and
  equals the top tier. Validation: Lower 5,510 (37.0 %), observed readmission 0.063; Elevated
  6,419 (43.0 %), 0.112; High 2,982 (20.0 %), 0.226 (prevalence 0.117). The Elevated band's rate is
  close to the prevalence, so it separates little on its own. Config: configs/module_c_risk_tiers.yaml
  (kept apart from the pre-registered training config); stored in metadata `risk_tiers`.
- **2026-12-05 – Module C middle tier renamed "Average risk".** Its validation readmission rate (0.112)
  is at the overall rate (0.117), so "Elevated risk" overstated it. Tier key `elevated` -> `average`
  in configs/module_c_risk_tiers.yaml and metadata `risk_tiers`; bounds, counts and the model are
  unchanged. Presentation only, decided before any test evaluation. The pre-registered binary
  `risk_categories` in configs/module_c_training.yaml is left as it was (not shown by the predictor).
- **2026-12-06 – Phase 07 test evaluation run once (run 1, completed).** Plan
  configs/evaluation_plan.yaml (sha256 631724c2...) committed before any test split was loaded;
  run from clean commit 02f758a; reports/evaluation/TEST_RUN.json holds the hashes of all 7 test
  splits, 11 model files and the Pima file. No model, threshold or plan item was changed after
  the results. Before the run, a dry run with validation standing in for test reproduced every
  selected model's and every refitted candidate's stored validation ROC-AUC. Results are final;
  full numbers in reports/evaluation/final_evaluation_report.md and test_results.json.
- **2026-12-06 – Phase 07 key findings (test, 95% bootstrap CIs).** Test ROC-AUC:
  - Module A `elevated_risk` 0.770 (0.756-0.784);
  - Module A `undiagnosed_diabetes` 0.826 (0.797-0.852);
  - Module B `kidney_reduced` (primary kidney) 0.746 (0.711-0.781); full `kidney` 0.801;
  - Module B `cardiovascular` 0.712 (0.677-0.750);
  - Module B `eye` 0.666 (0.617-0.710);
  - Module B `neuropathy` 0.664 (0.584-0.743);
  - Module C `readmit_30d` 0.669 (0.653-0.686).

  Flags:
  - **Val->test drop.** Only neuropathy is flagged: 0.096 (CI -0.006 to 0.204). Its validation
    (0.759) was already well above its CV mean (0.668), so this looks like regression from a
    lucky validation draw (219 test rows, 69 positives).
  - **Calibration.** No observed/expected or slope flags; all O/E are 0.92-1.09 and slopes
    0.87-1.11. Max-bin flags only, in sparse high-risk bins (n 56-167).
  - **Subgroups (> 0.05 below overall, >= 30 positives).**
    - Age 60+ for A `elevated_risk` (0.668), A `undiagnosed_diabetes` (0.751) and B
      `cardiovascular` (0.645).
    - NH Black for A `elevated_risk` (0.677) and B `eye` (0.601).
    - Mexican American for B `kidney` (0.724) and `kidney_reduced` (0.649), plus age 40-59 for
      `kidney_reduced`.
    - Age [90-100) for C (0.578, 49 positives).
    - The validation Mexican American gap in Module A did not recur on test (0.799).

  Specific checks:
  - **bp_method.** Test is oscillometric; DBP is about 4-5 mmHg higher on test vs train in
    Module B. The no-BP variants did not differ materially from the parents (paired ROC-AUC
    parent - variant: kidney 0.009, -0.006 to 0.026; CVD -0.010, -0.022 to 0.001).
  - **Pima sanity check** (3 features). ROC-AUC on Pima 0.736 (`elevated_risk` model) and 0.729
    (`undiagnosed_diabetes`), similar to NHANES test (0.721 / 0.754).

  Surprises (reported only; no switch):
  - Eye: the paired test difference LR - XGBoost is -0.024 (-0.046 to -0.003).
  - Kidney: LR beat the boosted models (kidney_reduced LR - XGBoost +0.024, 0.007 to 0.043).

  Other notes:
  - **Survival (exploratory).** Scored on 12 cardiovascular deaths, not the plan's 13: one event
    row had zero or missing follow-up and was dropped by the training cleaning rule. C-index
    0.853 (0.751-0.934).
  - **Module C tiers on test.** Lower 0.056, Average 0.114, High 0.210 (prevalence 0.111);
    capacity flagged 19.5%.
  - **Report header fixed (2026-12-06).** The first report header said "Run: 1 (started)"
    because it was written before the lock was marked completed. By the user's decision it was
    regenerated from the saved test_results.json by scripts/regenerate_evaluation_report.py
    (no test split opened; TEST_RUN.json bytes checked unchanged, still 1 run). Only the header
    line changed. evaluate_all.py now rewrites the report after completion.
- **2026-12-06 – Phase 08 explainers (configs/xai.yaml).** Models unchanged; SHAP reads TRAIN
  (background) and VALIDATION (summaries) only, through model-metadata paths with hash and
  test-manifest checks. LR -> LinearExplainer, trees -> interventional TreeExplainer (CatBoost:
  tree-path-dependent). The base model before calibration is explained: log-odds for LR and
  boosted trees, but **probability for the random forest** (Module C): a forest's log-odds is
  not additive over trees, so it cannot be split exactly. Sigmoid/isotonic calibration is
  monotonic, so ranks and directions carry over; values are not calibrated-probability units.
  Additivity (base + sum SHAP = explained output, tol 1e-4) is checked on every call.
- **2026-12-06 – Phase 08 backgrounds.** 500 labelled TRAIN rows per model, seed 42;
  `xai_background.json` (committed) holds row positions and the model, metadata and TRAIN
  hashes; the cached parquet is git-ignored. A background whose hashes do not match is refused.
- **2026-12-06 – Phase 08 global summaries.** One-hot and missing-indicator columns are summed to
  the original feature. Module C SHAP uses a seeded 3,000-row VALIDATION subsample (about 0.1 s
  per row for the forest); permutation importance (ROC-AUC drop of the base model, 5 shuffles)
  uses every VALIDATION row. Large rank gaps (top 10, >= 5 ranks) are listed with correlated /
  derived partners and a flag when the permutation drop is within 2 SD of zero. Results in
  reports/xai/xai_report.md (SHAP vs permutation Spearman 0.65-0.86).
- **2026-12-06 – Phase 08 patient explanations.** Top 3 up / down, friendly names and units from
  configs/feature_display.yaml (shared with API and UI), waterfall JSON (top 10 + "other"), text
  ending with the fixed research-prototype sentence; schema in
  documentation/api/explanation_schema.md. `predict_one(explain=True)` / `predict_batch(explain=
  "top3")`; non-ok rows and complications never get explanations; `explain=False` output is
  unchanged (tested). Module C batch with explanations is slow (about 29 s per 1,000 rows on the
  dev machine, 8 workers); Phase 09 should cap or queue it.
- **2026-12-06 – Phase 08 findings to keep in mind (reported, nothing changed).** The Module B
  predictor serves the full `kidney` model (with BUN), while Phase 07 made `kidney_reduced` the
  primary kidney result; decide in Phase 09 which one the API returns. Missing labs push some
  estimates up sharply (e.g. full kidney model: BUN / uric acid "not provided"), a missingness
  pattern of the training data. Collinear BP inputs give counter-intuitive signs in some LR
  models (e.g. Module A "told of high blood pressure" lowers the estimate next to BP medication).
  The Module C forest's base value (about 0.43) is far above prevalence because of class
  weighting; calibration corrects the probability, not the SHAP scale.
- **2026-12-06 – Phase 08 follow-up: presentation only, before push.** No model, threshold or
  SHAP-computation change. The global summaries and the examples' validation rows and
  probabilities are unchanged. Explanation schema 1.1.
  - **Module B kidney default.** The predictor serves `kidney_reduced` (no BUN / uric acid) as
    `complications.kidney`, resolving the Phase 08 finding above. The full model is
    research-only: `kidney_full`, marked `research_model: true`, appears only with
    `include_research_models=True` (batch: `kidney_full_*` columns).
  - **Not-provided values.**
    - **What counts.** None / NaN, or the categorical "Missing" category.
    - **Where they go.** They are kept out of the top-3 lists and the text, summed into
      `not_provided`, and added as a "Values not provided" waterfall step.
    - **Note.** At >= 5% share (`missing_note_min_share` in configs/feature_display.yaml), the
      text and notes add "Some values were not provided, so this estimate is less certain."
    - **Raw values.** Every raw per-feature contribution stays in `details` (research use).
  - **Display groups** (configs/feature_display.yaml `groups`).
    - **Members.** Blood pressure (SBP, DBP, told_high_bp, on_bp_meds, hypertension); Body size
      (BMI, waist, WHtR, height, weight); Alcohol use (drinks per day, alcohol past year);
      Prior hospital use (inpatient, emergency, outpatient, total visits).
    - **Summing.** Each group sums the SHAP of its provided members; grouped sums equal
      ungrouped sums (tested).
    - **Left ungrouped by the spec.** BMI category and age group are shown on their own.
  - **UI-safe fields.**
    - **Fields.** Display items, waterfall steps and `not_provided` carry `direction` and
      `share` (% of all display-level |contributions|; they add up to 100).
    - **UI rule.** The UI shows direction + share only, never raw SHAP (scales differ; the
      forest's base value of 0.43 is a class-weighting artefact).
    - **Batch cells.** `Name (value) [direction, share%]`.
  - **Latency.** Re-measured: 1,000 rows with explanations take 1.04 s (A), 1.36 s (B) and
    29.7 s (C).
- **2026-12-06 – Phase 09 API is a thin wrapper.** No model logic in `backend/`: individual
  responses are the predictor output plus `model_versions` (golden tests compare API JSON with
  `predict_one` and batch files with `predict_batch`). numpy scalars are converted by type only.
  The registry loads all 9 models at startup with the predictors' hash checks and requires each
  explainer's `xai_background.json`; `FAIL_FAST=true` stops startup, `false` serves 503 and
  `/ready` false. Deployments therefore need `models/` **and** the processed TRAIN splits
  (explanation backgrounds are rebuilt from TRAIN rows by position).
- **2026-12-06 – Phase 09 combined request.** Sections demographics, measurements, labs, diabetes,
  **history** (added: BP / cholesterol / CVD history, smoking, alcohol, sedentary time) and
  optional hospital_encounter, generated from the module schemas. A and B are always called and
  their own eligibility decides (`not_applicable`); C only when an encounter is given. Range checks
  stay per module, so one invalid module never blocks another. C defaults when the encounter omits
  them: age from demographics, sex -> gender, race_ethnicity -> UCI race (nh_white Caucasian,
  nh_black AfricanAmerican, mexican_american / other_hispanic Hispanic, nh_asian Asian,
  other_multi Other). See documentation/api/combined.md.
- **2026-12-06 – Phase 09 batch rules.** File type by extension and content (415), size 413, rows
  and empty / unrecognised files 422. `explain=high_risk` (default) fills the top-3 columns only for
  rows in the positive category read from metadata (A risk_category, plus the lab-test columns when
  `recommend_lab_test`; B per complication; C the "High risk" tier), from the same top3 output as
  `all`. The `all` cap (EXPLAIN_ALL_MAX_ROWS_C, 1,000) counts Module C rows (combined: rows with an
  encounter). Extra columns are ignored (predictor behaviour). Jobs run in a process pool (thread
  mode for tests), in chunks; chunk results are combined with dtypes inferred over the whole file
  so they do not depend on chunk boundaries. Results stored as parquet + CSV; XLSX built on first
  download. Failure reasons hold the error type only. Jobs left queued / running are failed at
  startup.
- **2026-12-06 – Phase 09 privacy.** `STORE_INPUTS=false` by default: records keep outputs, model
  versions and the caller's pseudonymous patient_id; uploads are deleted after processing; results
  files expire after RESULTS_TTL_HOURS (410 afterwards) while job counts and records stay.
  `audit_log` holds route templates, request IDs, status codes and counts only; logs hold no
  field values (tested). Explanation blocks in stored outputs quote feature values. See
  documentation/api/privacy.md.
- **2026-12-06 – Phase 09 response examples are generated.** OpenAPI response examples come from
  `scripts/generate_api_examples.py` (real models, fictional inputs) into
  backend/app/schemas/example_responses/; re-run after any model change.
- **2026-12-06 – Phase 09 database: Neon PostgreSQL.** `DATABASE_URL` = Neon **pooled** URL (API and
  job workers), `DATABASE_URL_DIRECT` = **direct** URL (Alembic CLI and `AUTO_MIGRATE`; falls back
  to `DATABASE_URL`). Both live only in `.env` and are never printed, logged or committed.
  `postgres(ql)://` is rewritten to `postgresql+psycopg://` keeping the query string; PostgreSQL
  engines use `pool_pre_ping`, pool 2 + 3 overflow, 300 s recycle, and no server-side prepared
  statements on `-pooler` hosts. `alembic upgrade head` was run against Neon on 2026-12-06
  (revision `0001_initial`, server 18.7). Tests never touch Neon: tests/conftest.py forces SQLite
  and blocks psycopg connections; scripts that build their own Settings set
  `database_url_direct=None`. `scripts/check_db.py` checks the connection.
- **2026-12-06 – Migration URL must name the app's database.** `migration_url()` (startup and Alembic
  CLI) raises `DatabaseMismatchError` when `DATABASE_URL_DIRECT` reaches another database than
  `DATABASE_URL` (driver, user, host without `-pooler`, database name), so overriding only
  `DATABASE_URL` (e.g. SQLite for a local run) can never migrate Neon. Local demo and latency runs
  use SQLite with both URLs overridden; nothing demo-related is written to Neon. Neon checked after
  review: pooled and direct connections OK, revision `0001_initial` (no new upgrade needed).
- **2026-12-06 – Phase 09 API latency (reports/api/latency.json, dev machine, SQLite, in-process).**
  Startup 0.71 s. Individual median (explain on / off): A 66 / 38 ms, B 107 / 59 ms, C 226 / 44 ms,
  combined 313 / 91 ms. Batch of 1,000 rows after a warm-up job (process pool): A 0.24 / 1.50 /
  1.22 s (none / high_risk / all), B 0.46 / 1.33 / 1.27 s, C 0.29 / 0.29 / 34.5 s, combined
  0.73 / 1.70 s (none / high_risk). The latency rows repeat one example per module, so C
  `high_risk` explained no rows (all "Average risk"); C `all` (34.5 s) is the worst case and the
  reason for the 1,000-row cap.
- **2026-12-06 – Formatter of record is black.** pre-commit runs black (and ruff lint); the whole
  codebase passes `black --check`. `ruff format` (0.17) disagrees with black on 9 older files and
  produces a file black cannot parse (`# fmt: skip` inside a list), so it is not applied.
- **2026-12-06 – Phase 10 frontend is API-only.** `frontend/` (Vite, React 19, TypeScript strict,
  React Router, TanStack Query, react-hook-form + zod, Tailwind v4 + shadcn-style primitives,
  Recharts) holds no model logic: every probability, tier, threshold, explanation and metric comes
  from an API response or a backend-generated file. TypeScript is pinned to 5.9 (TS 7 breaks
  typescript-eslint and openapi-typescript).
- **2026-12-06 – Phase 10 build-time metadata.** `scripts/export_frontend_meta.py` writes
  `frontend/openapi.json` (-> `npm run gen:api` types), the template data dictionary (labels, units,
  ranges, "Needed for" core fields, which OpenAPI does not carry), feature_display.json and the
  Phase 07 model cards (the API does not serve them). `scripts/export_frontend_fixtures.py` runs the
  API in-process on SQLite to produce the MSW test fixtures. Nothing in either is hand-written;
  re-run after any backend or model change.
- **2026-12-06 – Phase 10 form and report choices.** The form has a sixth step, History (the
  combined request's `history` section). The routing preview mirrors the predictors (A unless
  diagnosed / on medication / under 20 / pregnant; B if diagnosed; C if an encounter is entered;
  B duration = age at diagnosis or duration years; C age may come from demographics); the API's
  response is what the report shows. Research view (off by default) makes one extra
  `POST /predict/complications` call with `include_research_models` and `include_exploratory`;
  the combined endpoint has no such flags.
- **2026-12-06 – Phase 10 presentation rules.** Explanations show direction + share only, never
  raw SHAP. Global importance on /models is shown as % of the total mean |SHAP| (relative), with
  the permutation rank. Palette validated (dataviz validator, light and dark): tiers = one ordinal
  blue ramp, directions = orange / blue with arrows and words, series = 3 CVD-safe slots with
  legends and table views; statuses always carry icon + label.
- **2026-12-06 – Phase 10 privacy.** Patient data lives in React state / the query cache only; no
  localStorage, sessionStorage, cookies, IndexedDB or URL parameters (ESLint rule + a test that
  runs both flows). No API key in the bundle: a shared deployment needs a gateway, not `API_KEY`.
- **2026-12-06 – Phase 10 e2e isolation.** Playwright starts its own API on SQLite under
  `var/e2e/` (DATABASE_URL and DATABASE_URL_DIRECT overridden, API_KEY empty, thread executor) on
  dedicated ports (API 8765, web 5190) with `reuseExistingServer: false`, so it can never reach an
  API already running against Neon. `E2E_CHANNEL=msedge` uses the installed Edge (the Playwright
  Chromium download stalled on the dev machine). Screenshots: `SCREENSHOTS=1` ->
  documentation/screenshots/.
- **2026-12-06 – Frontend dev port 5180.** Vite runs on 5180 with `strictPort` (5173 / 5174 are
  common Vite defaults and were taken by other projects on the dev machine); the backend
  `CORS_ORIGINS` default and .env.example follow. A local `.env` with the old origin must be
  updated by hand.
- **2026-12-06 – Phase 11 test tiers.** `requires_models` / `requires_data` mark tests that need the
  git-ignored models or processed splits; tests/conftest.py skips them when absent. Everything
  else runs on a fresh clone against committed synthetic fixture models (tests/fixtures/models/,
  743 KiB, built by scripts/build_test_fixtures.py with the real pipeline code; their numbers
  mean nothing). Fixture explainers use 200 background rows: with 100, one synthetic tree model
  failed the 1e-4 SHAP additivity check. `.gitattributes` marks model and data files binary so
  their hash-checked bytes never change. CI installs `requirements-lock.txt` (pinned freeze of the
  reference venv) so the fixture pickles load with the versions they were built with.
- **2026-12-06 – Phase 11 golden regression.** tests/integration/golden/module_{a,b,c}.json hold 50
  VALIDATION row positions per module (seed 42), the split SHA-256, model versions and the projected
  API outputs (status, probability, category, flags, top-3 factors); no patient inputs (rebuilt from
  the splits). A cross-check ties them to the models: every probability equals the stored model
  scoring the stored feature row (A, B kidney_reduced / CVD / eye, C). Regenerate
  (scripts/generate_golden.py) only after a deliberate, logged model change.
- **2026-12-06 – Phase 11 security design.**
  - **Rate limiting.** In-memory token buckets per client and per API process (default 120
    requests/min; batch uploads 10/min, own bucket), 429 + `Retry-After`; health, ready and docs
    exempt. Client = socket peer, or the first `X-Forwarded-For` entry only with
    `TRUST_PROXY_HEADERS=true`. Several processes multiply the limit: limit at the gateway too.
  - **Uploads.** Extension + content; whole-file UTF-8 for CSV; XLSX without macros, embedded
    objects or external links; unpacked size, entry count, compression ratio and cell count checked
    before pandas; column limit. Downloads escape formula-leading text cells (`'` prefix; parquet
    keeps raw values; the UI strips it).
  - **Headers.** CSP `default-src 'none'; frame-ancestors 'none'` on the API (docs pages get a
    policy admitting jsDelivr), nosniff, `Referrer-Policy: no-referrer`, `X-Frame-Options`, COOP,
    Permissions-Policy, `no-store`; optional HSTS. Unhandled 500s get the same headers.
  - **Frontend CSP.** Built app: `script-src 'self'` (zod jitless, no eval), `style-src` keeps
    `'unsafe-inline'` for the dialog scroll lock's runtime `<style>`; `frame-ancestors` only via
    the host's header (`vite preview` sends it). Playwright e2e now runs against the built app.
  - **Not protected (documented in documentation/security.md).** No per-user auth; a job is
    readable by anyone holding its ID (and the API key) until expiry.
- **2026-12-06 – Phase 11 accessibility fixes (axe-core, serious/critical).** Home link name now
  matches its text; chart wrappers are `inert` (tables are the accessible view); scrollable tables
  are focusable regions; step-counter contrast. Light-mode tier ramp middle / high steps darkened
  (#257de0 -> #1f74d6, #0f4a96 -> #0c4088) so badge text reaches 4.5:1; re-validated (adjacent
  normal-vision ΔE 18.3, CVD 17.4; the categorical-only lightness-band check is not applicable).
- **2026-12-06 – Phase 11 wording.** tests/test_wording.py bans causal and advice language in UI
  strings, display config and API messages ("consider" and "recommend" included). By the user's
  decision, Module A's screening recommendation "Consider an HbA1c or fasting glucose test"
  (decided 2026-12-05) stays unchanged as the one explicit, documented allowlisted exception
  (`ALLOWED` in the test, pinned by `test_lab_test_prompt_is_pinned`; explained in the wording
  section of documentation/testing/manual_checklist.md).
- **2026-12-06 – Stored hashes of committed text files are LF-normalised.** CI failed on main
  (0e4cf6c) because `xai_background.json` `metadata_sha256` and `feature_display.json`
  `source_sha256` hashed raw bytes: the Windows checkout (core.autocrlf=true) has CRLF, Linux CI
  has LF. Both now use `sha256_text` (shared/utilities/download.py: text read with universal
  newlines, encoded UTF-8); the 16 committed background records were updated to it (positions,
  models and SHAP unchanged). Binary artefacts (joblib, parquet, xpt) keep raw-byte
  `sha256_file`. The evaluation lock's `plan_sha256` already equals the LF hash and is left
  untouched. `scripts/ci_local.{sh,ps1}` run the CI jobs in a fresh LF clone; run before pushing.
- **2026-12-06 – Phase 12 reproducibility.** `scripts/verify_reproducibility.py` compares selected
  models strictly (metadata within 1e-12, model bytes) and retrained non-selected candidates'
  bootstrap CIs within 1e-6; candidates it does not retrain are listed. The run from commit
  6adac5b passed (reports/reproducibility/verify_result.json, 28.5 min). The scratch copy
  hard-links only raw data files, and every rebuild script reads and writes under
  `GLUCOGUARD_ROOT` (tested): `train_module_b_variants.py`, `risk_tiers_module_c.py` and
  `explain_models.py` used to write into the checkout. One run did rewrite the no-BP variants
  there; the files were byte-identical except `created_at` and line endings, and were restored.
- **2026-12-06 – Phase 12 container.** One image serves the API (`/api/v1`) and the built
  frontend (`/`, SPA fallback, CSP matching frontend/csp.ts) from one origin, so CORS is off.
  - **Runtime.** Gunicorn with one uvicorn worker, uid 1000, port 7860.
  - **Dependencies.** `requirements-runtime.txt` installed with the lock as constraints.
  - **Models.** Never copied from the working tree. `scripts/fetch_models.py` downloads the
    release bundle and installs it only after checking the zip SHA-256 pinned in
    configs/release.yaml (the URL can be overridden by `MODELS_RELEASE_URL`, the hash cannot),
    the manifest, the committed JSON files and every model hash. It refuses to start
    otherwise.
  - **Bundle.** Deterministic (`ZIP_STORED`, fixed timestamps), 38 files, sha256
    7acdf4d6....
  - **Process settings.** Batch pool `spawn`; `JOB_WORKERS=1`; `EXPLAIN_WORKERS=1`.
- **2026-12-06 – EXPLAIN_WORKERS.** Module C batch explanations used min(8, CPUs - 1) loky
  workers of about 240 MiB each, which stayed alive after the job. `os.cpu_count()` in a
  container is the host's count. The worker count is now an env setting (image and compose:
  1). Explanations are identical (existing serial vs parallel test).
  - **Measured with the real models** (reports/deploy/runtime_local.json, Windows RSS):
    ready in 4.47 s, idle 366 MiB, peak 792 MiB, 750 MiB after a batch.
  - **Before the change**, the slowest job peaked at 3.1 GB.
- **2026-12-06 – Rate limiting behind a proxy.** `TRUST_PROXY_HEADERS=true` with
  `TRUSTED_PROXY_HOPS` (default 1) keys clients by the X-Forwarded-For entry that many hops from
  the right. The hop count of each platform is undocumented; documentation/deployment.md gives
  a two-network check after deploying.
- **2026-12-06 – Public demo notice.** "Public research demo — do not enter real patient
  information." shows on the assessment form, on the batch upload
  card and in the printed report. With `PUBLIC_DEMO=true` (image and compose; default false)
  batch CSV / XLSX downloads add a `notice` column and an about-sheet line. The stored parquet
  and the prediction columns are unchanged (tested).
- **2026-12-06 – Deployment target: Hugging Face Spaces, with two constraints found in the HF
  docs.**
  - **Plan.** Docker Spaces need a paid plan (PRO) on personal accounts.
  - **Network.** Outbound traffic is limited to ports 80, 443 and 8080, so Neon (5432) is
    unreachable from a Space.
  - **Consequence.** The Space therefore uses SQLite inside the container with
    `AUTO_MIGRATE=true`: its disk is non-persistent, so the file is new on every start. This is
    the only exception to the one-off migration rule.
  - **Alternatives.** Render and Railway can use Neon with `AUTO_MIGRATE=false` and a one-off
    `alembic upgrade head`. Their free tiers (512 MB / 0.5 GB) are below the measured footprint.
  - **Code to the Space.** `deploy/hf-space/make_snapshot.sh` pushes a history-free snapshot of
    the Docker build context only, because the Hub refuses binary files without Xet / LFS.
- **2026-12-06 – CI container job.** It builds the image, runs PostgreSQL and a one-off migration,
  then starts the app with a bundle of the synthetic fixture models
  (`deploy/ci/prepare_fixture_bundle.py`, mounted over configs/release.yaml and models/). Then
  `scripts/smoke_test_deploy.py --expect-demo-notice` runs. The job reports image size, time to
  ready and docker stats memory as notices; these are for fixture models. Docker is not
  installed on the dev machine, so the image was verified another way: a local copy of the
  build context with the real models (smoke test 8/8) and a frontend build from the Space
  snapshot.
- **2026-12-06 – Report numbers are checked.** `scripts/check_report_numbers.py` (CI backend job,
  ci_local) requires every number in `<!-- numbers: files -->` regions of the README, the final
  report and the guides to appear in the named committed files at the shown precision. A number
  with 3+ decimals outside a region fails.
- **2026-12-06 – Version 1.0.0.** Set for the API, the Python package and the frontend. The
  licences: MIT for code and documentation; datasets keep their publishers' terms
  (DATA_LICENSES.md).
  - **NHANES / LMF.** NCHS data use restrictions; no public-domain statement found.
  - **UCI 296.** CC BY 4.0.
  - **Pima.** The download source (plotly/datasets) states no terms for the file; OpenML could
    not be checked.
  - **Bundle.** The release bundle includes TRAIN rows (SHAP backgrounds), so the dataset
    terms apply to it.
- **2026-12-07 – Assessment form audit (branch fix/form-and-print).** Models, thresholds and
  predictions are unchanged; the API still accepts every field.
  - **Audit.** documentation/form_fields.md is generated by scripts/audit_form_fields.py from
    the model metadata, the predictors' field maps and configs/form_layout.yaml (a test checks
    it is current). No combined-request field is unused: every one feeds a model, a derived
    feature or an eligibility rule.
  - **Derived, not asked (14).** BMI (predictors compute it from height and weight),
    diabetes_duration_years (age at diagnosis is asked), taking_diabetes_medication (insulin or
    pills), encounter age / age band / gender / race (from demographics), and the Module C
    medication summary (insulin, metformin, 4 counts, on_diabetes_medication). The form shows
    them read-only; derived.test.ts checks its formulas against values computed by the
    predictors' code (form_meta.json `examples`).
  - **Module C drug list.** The 23 UCI drug columns (configs/module_c.yaml) are asked as
    No / Steady / Up / Down, default "No", and summarised exactly as in training. On TRAIN,
    diabetesMed == "Yes" exactly when a drug is not "No", so it is derived; `change` == "Ch"
    also covers switches without Up/Down (13,468 TRAIN rows), so `medication_changed` stays a
    question, sent as yes when a drug is Up or Down. The default list alone does not count as
    an entered encounter.
  - **Layout.** Each section: Required (core fields marked *, plus routing / eligibility
    questions), computed values, collapsed "More details — improves accuracy". Step buttons
    count missing core fields; the Review step lists per module "will run" / "missing".
  - **API examples.** The two combined examples gained height and weight consistent with their
    BMI (33.0 and 29.5), so the form keeps BMI when loading them. Module A's undiagnosed
    example output changes (height and weight are Module A features); response examples and
    frontend fixtures were regenerated.
- **2026-12-07 – Explanation display group "Age".** Age and age group (Module A) form one display
  group, like Blood pressure / Body size; an empty member label shows the value alone
  ("age (52 years, age group 40-59)"). Presentation only: the golden files were regenerated and
  every status, probability, category and flag is identical (Module A 47 rows and Module B 48
  rows differ only in factor names, shares or order; Module C unchanged).
- **2026-12-07 – Printed report.** Module cards may break across pages (no card-level
  break-inside: avoid, which left near-empty pages); a sub-card's header stays with its first
  lines and headings avoid a break after them. The research notice prints once at the top (with
  the demo notice and the overall disclaimer) and once in the footer; module disclaimers and
  explanation texts print without their own copy of it (module-specific caveats kept).
  e2e/print.spec.ts prints the report to PDF and fails if a page other than the last carries
  less than 40 % of the median page's text (the old layout: a page with only a card header).
  *(Notice placement superseded by "Research-prototype notice box removed" below.)*
- **2026-12-07 – UI restyle (branch feat/ui-restyle).** Presentation only: no API, model or wording
  change. Tokens from the design/stitch design system (deep teal #0F766E on mint surfaces, Plus
  Jakarta Sans, radii 6-24 px, soft teal shadow) are CSS variables (light and dark) + Tailwind
  `@theme` in frontend/src/index.css; fonts self-hosted (@fontsource-variable, OFL). Design
  placeholder text (clinical claims, other datasets, invented model names and metrics) and its
  logo / illustration were not used; the logo is our own droplet mark. Palettes re-validated with
  the dataviz validator: tiers teal ordinal ramp (light #4fbfae / #0f766e / #0b3d3a, dark
  #115e59 / #14b8a6 / #99f6e4), directions orange #c2410c / teal #0d9488 (dark #ea580c / #0d9488),
  series teal / orange / violet. Teal direction text uses the primary token (the #0d9488 mark is
  below 4.5:1 as text). Statuses: ok teal, insufficient amber, not applicable slate, invalid
  violet. Vitest must be started from a `C:` (upper-case) working directory on Windows; `c:` makes
  it fail with "failed to find the runner".
- **2026-12-07 – Form order (branch fix/form-order).** Models, thresholds and predictions are
  unchanged; the API still accepts every field.
  - **Single source.** configs/form_layout.yaml `steps` (sections, sub-sections, items, `*`
    required, `show_if`, `research`, `auto`, the encounter `toggle`) is read through
    backend/app/services/form_layout.py by the form, its Review step, the report's "Information
    provided" page (printed on its own page), demo_data/super_cases.json, the manual test sheet
    and form_fields.md. tests/backend/test_form_order.py and the Vitest / Playwright order tests
    fail on any other order.
  - **Visibility = sending.** Hidden inputs are not sent: HbA1c and age at diagnosis only when
    diagnosed (HbA1c defines the Module A label), pregnancy only for women, BUN and history of
    CVD only in Research view (shared in-memory state), the encounter only with its switch on.
  - **By the user's decisions.** Treatment (insulin / pills) stays visible when not diagnosed,
    because it decides Module A eligibility. Payer and specialty (served Module C features)
    were added to 7a Admission. The diagnosis-group inputs were removed: the code box takes an
    ICD-9 or ICD-10 code. Age band was already computed from age, so no Module C input changed.
  - **ICD-9 names.** Official titles (CMS v32 billable codes, else the NCHS 2011 tabular list;
    SHA-256 pinned in configs/icd9_names.yaml) for the 874 codes in the Module C TRAIN
    encounters, built by scripts/build_icd9_codes.py.
  - **P1–P5.** Fictional inputs (demo_data/super_cases.yaml) were drafted by Claude at the
    user's request. scripts/build_super_cases.py records the form's request and the real
    models' outputs, and a requires_models test re-checks them. Vitest checks the form sends
    exactly that request; Playwright checks the live outputs.
  - **Mobile.** Footer links got 24 px targets (axe target-size, seen only at phone width).
- **2026-12-07 – Printable patient report (branch feat/print-report).** Presentation only: models,
  thresholds, predictions and wording rules unchanged (golden tests pass).
  - **Privacy.** Built only from the in-memory form values and the API response. The report ID
    (`GG-XXXX-XXXX`) is made in the browser; the "Prepared for" label is printed only. Nothing
    new is sent or stored (Vitest checks web storage and every request body).
  - **Running header and footer.** CSS `@page` margin boxes (logo, notice, report ID, patient ID,
    generated time; version, "Page X of Y", notice), injected as a `<style>` from
    frontend/src/lib/printPage.ts. The notice prints in header and footer only. *(Notice later
    removed from header and footer; see "Research-prototype notice box removed" below.)*
  - **Completeness and "Not provided".** From the field audit's roles (form_meta.json `roles`):
    core and recommended inputs count, research-only ones only in Research view, eligibility
    questions never; hidden inputs are not counted. The API's `missing_optional_fields` was not
    used (it includes derived and research-only fields).
  - **Baseline.** "Population baseline" = the model's validation prevalence from `/models`.
  - **Samples and sheet.** `SCREENSHOTS=1` print test writes documentation/sample_reports/
    (P1–P5). scripts/build_super_cases.py also writes the full responses
    (frontend/src/test/fixtures/super_case_results.json); the manual test sheet lists per patient
    every input and expected output and is cross-checked against the rendered report by Vitest.
- **2026-12-07 – Blue redesign and responsive layout (branch UI_New_design).** Presentation only:
  no API, model, threshold or wording change.
  - **Palette.** new_design/stitch is the earlier layout in clinical blue (#1D4ED8 on ice-blue
    surfaces); only the CSS variables changed (frontend/src/index.css, light, dark and the
    light-print copy), plus the favicon and the print header logo. Re-validated with the dataviz
    validator: series blue #2563eb / orange #ea580c / violet #7c3aed (dark #3b82f6 / #ea580c /
    #8b5cf6); tiers one-hue blue ramp light #7fb0f5 / #1d4ed8 / #172554, dark #1d4ed8 /
    #60a5fa / #bfdbfe; directions orange #c2410c / blue #2563eb (dark #ea580c / #3b82f6).
    Badge and body text pairs >= 4.5:1; axe passes in both themes.
  - **Home image.** new_design/home_page_image.jpg (supplied by the user) in the template's hero
    position, as WebP 800 / 1600 px (22 / 62 KB, frontend/src/assets/), decorative (alt="").
  - **Responsive.** Below 768 px the main navigation is a menu drawer (closes on navigation and
    Escape); grid children may shrink (`:where(.grid) > * { min-width: 0 }`); scroll regions are
    `relative` so sr-only text inside wide tables cannot widen the page; model-card tables
    scroll; the report's "At a glance" is cards on phones (table on tablet, desktop and print).
    e2e/responsive.spec.ts checks every page at 360 / 390 / 768 / 1024 / 1440 px for sideways
    overflow (RESPONSIVE_SHOTS=1 saves screenshots to var/e2e/responsive/).
- **2026-12-07 – Top banner removed, light theme by default (by the user's decision, branch
  UI_New_design).** The page-wide notice strip ("Research prototype — not for clinical
  diagnosis." / "Public research demo — do not enter real patient information.") is no longer
  shown. The research-prototype statement stays on every screen in the footer ("GlucoGuard AI is
  a research prototype. It is not a medical device…") and in the printed report's header and
  footer; the demo notice stays on the assessment form, the batch upload card, the report and
  the batch exports. The app opens in light mode whatever the OS setting; dark mode only by the
  header toggle (still in memory only). Tests: DemoWarning.test.tsx, theme.test.tsx.
- **2026-12-07 – Research-prototype notice box removed (by the user's decision, branch
  UI_New_design).** The report's warning box ("Research prototype — not for clinical diagnosis."
  with the overall disclaimer) is gone, and the printed page header and footer no longer carry
  the notice (header: logo, report ID, patient ID, generated time; footer: version, "Page X of
  Y"). The trailing notice sentence of module disclaimers and explanation texts is not shown
  (`withoutPrototypeNotice`), and the Models page hides the cards' opening and closing notice
  line; API responses, model cards and batch exports are unchanged. What stays: the footer of
  every screen ("GlucoGuard AI is a research prototype. It is not a medical device…"), the
  printed limitations page ("not a medical device and has not been clinically validated"),
  module-specific caveats and the demo notice. tests/test_wording.py now pins the footer
  statement; Report.test.tsx, report.test.ts and e2e/print.spec.ts check the notice is absent.
- **2026-12-07 – Required features (branch feat/required-features).** Models, thresholds,
  predictors and wording rules unchanged (golden tests pass).
  - **Source.** configs/required_fields.yaml is generated by scripts/build_required_fields.py
    from the served models' `features` in models/*/metadata.json and the predictors' field maps
    (derived features count through their source inputs: BMI = BMI or height + weight,
    hypertension = SBP, DBP, told / medication, duration = age at diagnosis or duration years);
    CI checks it is current. Form inputs: Module A 21, Module B 18 (kidney_reduced,
    cardiovascular, eye, neuropathy), Module C 22; Research view adds BUN, uric acid and history
    of CVD when B runs. The routing questions are always required. Skip rules follow the
    predictors (no BP medication after "never told", no drinks after "no alcohol").
  - **Form.** Every input of a module that will run is required (`*`, updated live); choice
    lists start empty; "Get report" is disabled until complete, with a linked summary, step
    badges and per-module missing lists. The drug list keeps its "No" default as an answer.
  - **API.** Optional `strict=true` on the three module endpoints and combined: 422
    `required-fields-missing` with `field_errors` for modules that would run. Default false
    (unchanged behaviour); the form always sends true. Batch stays lenient: template headers of
    required columns carry `*` (dropped on read), the dictionary has `required_for`, and the job
    summary has `rows_missing_required` per module.
  - **P1–P5.** Research inputs added (P3 BUN, CVD history; P4 uric acid, BUN, CVD history; P5
    uric acid, BUN, CVD history, diag_3 "719"), so no example has a "not provided" value. All
    outputs unchanged except P5 readmission 0.0281 -> 0.0296 (third diagnosis now given; still
    "Lower risk").
- **2026-12-07 – Free deployment: Render (API) + Vercel (frontend) + Neon (branch
  feat/deploy-render-vercel).** Models, thresholds and predictions unchanged (golden tests pass;
  a test compares the profile's outputs with the default's).
  - **Render.** `render.yaml` Blueprint: one Docker web service, free plan, health check
    `/api/v1/health`, secrets (`DATABASE_URL`, `DATABASE_URL_DIRECT`, CORS values) as
    `sync: false` placeholders. Models are fetched and verified at **build** time
    (`FETCH_MODELS_AT_BUILD=true`; Render passes env vars as build args). A private release uses
    `MODELS_RELEASE_URL` = the asset's API URL and a Render secret file `MODELS_RELEASE_TOKEN`
    (BuildKit secret; sent only to the asset host, never on the redirect).
  - **`RUNTIME_PROFILE=render-free`** (backend/app/config.py `RENDER_FREE`; explicit env values
    win): thread batch jobs, in-process explanations, 1,000-row files, explain default `none`,
    `high_risk` only for files up to 200 rows, `explain=all` refused for files with Module C
    rows (422 `explain-disabled`), research / exploratory Module B models loaded on first use
    (files checked at startup; versions and descriptions from metadata.json), gc +
    `malloc_trim` after jobs. `GET /api/v1/limits` reports the values; the Batch page uses it.
    The image no longer sets `JOB_EXECUTOR` (it would override the profile).
  - **Memory.** Real models, profile on, Windows RSS: peak 403.8 MiB over the smoke prediction,
    a 1,000-row batch and the worst case (200 x P4, every row explained);
    reports/deploy/runtime_render_free.json. The CI job "Render free profile" runs the image
    with `--memory=512m` and fails above 450 MiB working set or on an OOM kill. It uses the
    real models only once the v1.0.0 release asset is published (it was 404 on 2026-12-07);
    until then it measures the fixture models and warns.
  - **CORS.** `CORS_ORIGINS` (production URL) plus optional `CORS_ORIGIN_REGEX` for previews,
    which must be anchored `^https://...$`. Production on Render: `AUTO_MIGRATE=false` (one-off
    `alembic upgrade head` from the developer's machine), `STORE_INPUTS=false`, rate limits on,
    `TRUST_PROXY_HEADERS=true` with 1 hop (Render does not document X-Forwarded-For; checked
    after deploying with the two-network test).
  - **Vercel.** `frontend/vercel.json` (Root Directory `frontend`): SPA rewrite except
    `/assets/`, header CSP whose `connect-src` allows only the Render API, security headers,
    immutable caching for `/assets/`. On Vercel the build fails unless that header equals
    csp.ts's policy for `VITE_API_BASE_URL`.
  - **Waking.** A request without an answer after 3 s, a network error or a host 502/503/504
    shows "Waking up the server — this can take up to a minute on the free plan" with elapsed
    time, polling `/api/v1/ready`, instead of an error.
  - **Demo notice.** Placement unchanged (form, batch card, report, exports), by the user's
    decision; the request's "banner on every page" was not restored.
