# GlucoGuard AI: final report

**Version 1.0.0, 2026-12-06.** GlucoGuard AI is a research prototype, **not a clinical diagnosis
tool**. Its results come from public research data. They are not diagnostic accuracy, and they
do not show that any model improves care.

Every number in this report is copied from a committed file that the pipeline wrote. The HTML
comments in the source of this file name those files, and `scripts/check_report_numbers.py`
checks every number against them in CI.

## Abstract

<!-- numbers: reports/evaluation/final_evaluation_report.md -->
**Background.** Routine data could help in three places along the diabetes pathway:
finding adults with raised HbA1c who have no diagnosis, describing complications that come with
a diagnosed patient's profile, and flagging hospital discharges with a higher chance of early
readmission.

**Methods.** We built three independent engines:

- **Module A (early detection):** NHANES adults without diagnosed diabetes; HbA1c-defined
  labels.
- **Module B (complication associations):** NHANES adults with diagnosed diabetes;
  cross-sectional kidney, cardiovascular, eye and neuropathy indicators.
- **Module C (30-day readmission):** UCI Diabetes 130-US Hospitals encounters.

For each module:

- Model selection, calibration and thresholds followed rules fixed in configuration files
  before training. They used training and validation data only.
- The independent test sets were evaluated once, under a plan committed beforehand: a later
  NHANES cycle for A and B (neuropathy: a held-out split of 1999-2004), and a patient-grouped
  split for C.
- Predictions come with SHAP explanations. A FastAPI service and a React dashboard serve
  individual and batch predictions.

**Results.** Test ROC-AUC (95% bootstrap CI):

| Model | Test ROC-AUC (95% CI) |
|---|---|
| A, HbA1c >= 5.7% | 0.770 (0.756-0.784) |
| A, HbA1c >= 6.5% (drives a lab-test prompt) | 0.826 (0.797-0.852) |
| B, kidney indicator (reduced model, primary) | 0.746 (0.711-0.781) |
| B, cardiovascular disease | 0.712 (0.677-0.750) |
| B, retinopathy | 0.666 (0.617-0.710) |
| B, neuropathy | 0.664 (0.584-0.743) |
| C, 30-day readmission | 0.669 (0.653-0.686) |

- **Calibration.** Observed/expected stayed between 0.92 and 1.09.
- **Validation to test.** Only neuropathy dropped by more than the pre-registered 0.05 limit.
- **Subgroups.** Discrimination was lower in several subgroups, most often adults aged 60+.

**Conclusion.** The models rank people moderately well, and they hold up on data that played no
part in development. Modules A and B describe associations in cross-sectional survey data, and
Module C uses 1999-2008 hospital records from one database. None of the three is ready for
clinical use. The next step is a prospective, temporally separate validation.
<!-- numbers: off -->

## 1 Introduction

Diabetes care has three points where routine data might help:

- before diagnosis, to decide who should have a glucose test;
- after diagnosis, to see which complications a patient's profile is associated with;
- at hospital discharge, to decide who might need closer follow-up.

GlucoGuard AI is a research prototype that explores all three ("Detect, Protect, Predict").

| Module | Population | Output | Data |
|---|---|---|---|
| A, early detection | adults (20+) without diagnosed diabetes, not pregnant, not on diabetes medication | risk of HbA1c >= 5.7% ("elevated"); a separate model for HbA1c >= 6.5% drives the prompt "Consider an HbA1c or fasting glucose test" | NHANES |
| B, complication associations | adults with diagnosed diabetes | kidney, cardiovascular, eye and neuropathy indicators, one model each | NHANES (neuropathy: 1999-2004) |
| C, hospital outcome | encounters discharged alive and not to hospice | 30-day readmission | UCI Diabetes 130-US Hospitals |

The project follows six rules:

- no label-generating variable is ever a model input;
- test data are never touched during development;
- no number is written by hand;
- results are never described as diagnostic accuracy;
- every step is reproducible from public data;
- a module that cannot score a patient says so (`not_applicable`, `insufficient_data`) instead
  of guessing.

## 2 Related work

This report cites only the sources in [references.md](references.md).

- **Module C data.** Strack et al. (2014) built and described the Diabetes 130-US Hospitals
  database (Clore et al., 2014, UCI Machine Learning Repository). They used it to study how
  HbA1c measurement relates to readmission. Module C uses the same data for a different task:
  a patient-grouped readmission model with calibrated operating points.
- **Pima data.** Smith et al. (1988) introduced the Pima Indians data with the ADAP learning
  algorithm for forecasting diabetes onset. Here it serves only as a three-feature sanity check
  for Module A, not as training or validation data.
- **eGFR.** The kidney label uses the race-free CKD-EPI 2021 creatinine equation of Inker et
  al. (2021).
- **Explanations.** They use SHAP (Lundberg and Lee, 2017).
- **NHANES data.** The survey files and the public-use Linked Mortality Files come from the
  National Center for Health Statistics.

## 3 Data

### 3.1 Sources and cohorts

| Module | Data | Train / validation | Test |
|---|---|---|---|
| A | NHANES 2011-2018, 2021-2023 | 2011-2018, stratified 80/20 | the 2021-2023 cycle |
| B | NHANES 2011-2018 (neuropathy 1999-2004) | 2011-2016 | the 2017-2018 cycle; neuropathy: a stratified held-out split of 1999-2004 |
| C | UCI Diabetes 130-US Hospitals, 1999-2008 | patient-grouped 70/15 | the remaining patient-grouped 15% |

Cohort flows (CONSORT-style). All counts come from the cohort reports written by
`scripts/build_datasets.py`.

<!-- numbers: reports/data/early_detection_cohort.md -->
**Module A** (NHANES participants, n = 51,089):

| Step | Excluded | Remaining |
|---|---:|---:|
| Age >= 20 years | 20,663 | 30,426 |
| Not pregnant at exam | 288 | 30,138 |
| Diabetes question answered | 18 | 30,120 |
| No diagnosed diabetes | 4,212 | 25,908 |
| Not taking insulin | 6 | 25,902 |
| Not taking diabetes pills | 325 | 25,577 |
| HbA1c available | 3,467 | 22,110 |

Final cohort 22,110: train 13,827, validation 3,457, test 4,826 (2021-2023).
<!-- numbers: reports/data/complications_cohort.md -->
**Module B** (NHANES 2011-2018, n = 39,156; neuropathy 1999-2004, n = 31,126). In 2011-2018,
3,146 adults aged 20+ reported diagnosed diabetes; in 1999-2004, 1,536 did. A label had to be
determinable:

| Complication | Final cohort | Train | Validation | Test |
|---|---:|---:|---:|---:|
| Kidney (ACR and eGFR measured) | 2,857 | 1,648 | 413 | 796 |
| Cardiovascular (all five history questions answered) | 3,122 | 1,801 | 451 | 870 |
| Eye (retinopathy question answered) | 3,114 | 1,797 | 450 | 867 |
| Neuropathy (both feet tested, 1999-2004) | 1,095 | 700 | 176 | 219 |
| CV survival (linkage eligible, follow-up available; exploratory) | 3,021 | 1,751 | 438 | 832 |
<!-- numbers: reports/data/readmission_cohort.md -->
**Module C** (UCI encounters, n = 101,766). Encounters discharged to death or hospice cannot be
readmitted, so 2,423 were excluded. That leaves 99,343 encounters:

| Split | Encounters | Patients |
|---|---:|---:|
| Train | 69,519 | 48,993 |
| Validation | 14,911 | 10,498 |
| Test | 14,913 | 10,499 |

No patient appears in more than one split; this is asserted at build time.
<!-- numbers: off -->

### 3.2 Labels

- **Module A.**
  - `elevated_risk` = HbA1c >= 5.7%, and `undiagnosed_diabetes` = HbA1c >= 6.5%, for every
    participant.
  - Versions that use HbA1c or fasting glucose exist only in the fasting subsample and are kept
    for sensitivity analysis.
- **Module B.** All labels describe the same survey visit (cross-sectional):
  - kidney = ACR >= 30 mg/g or eGFR (CKD-EPI 2021) < 60;
  - cardiovascular = any self-reported history of coronary heart disease, angina, heart attack,
    heart failure or stroke;
  - eye = self-reported retinopathy;
  - neuropathy = at least one insensate monofilament site.
- **Module C.** `readmitted == "<30"` against everything else.

### 3.3 Leakage controls

- **Forbidden inputs.** HbA1c, glucose, insulin, eGFR and every diabetes-diagnosis question are
  never Module A inputs. Code and tests enforce this.
- **Variables excluded for leakage.** Triglycerides and LDL exist only in the fasting
  subsample, so whether they are missing reveals subsample membership; they are excluded. Two
  questionnaire items that shift sharply in the 2021-2023 redesign are also excluded from
  Module A.
- **Preprocessing.** Imputers, scalers and encoders are fitted on TRAIN only.
- **Module C splits.** They are grouped by `patient_nbr`.
- **Test protection.** Every split file must match the SHA-256 in its manifest. Training code
  refuses to load a test split.

## 4 Methods

<!-- numbers: configs/module_a.yaml, configs/module_a_training.yaml, configs/module_b.yaml, configs/module_c_training.yaml -->

- **Candidates.**
  - Module A: logistic regression, random forest, XGBoost and LightGBM.
  - Module B: logistic regression, LightGBM and XGBoost.
  - Module C: logistic regression, random forest, LightGBM, XGBoost and CatBoost.
  - Class imbalance is handled with class weights only (no resampling).
- **Selection.** Every module used a rule written in its configuration before training:
  - cross-validation on TRAIN: stratified for A and B, patient-grouped for C;
  - primary metric: ROC-AUC (PR-AUC for the HbA1c >= 6.5% model);
  - tie rule: models within a set tolerance of the best count as tied, and the simplest wins.
    The tolerance is 0.005 for A, 1 SD of fold scores for B and 1 SE for C.
- **Calibration.** Isotonic or sigmoid, chosen by cross-validated Brier score on TRAIN.
- **Thresholds.** Chosen on VALIDATION: the highest calibrated probability with sensitivity of
  at least 0.80. Module C adds a "capacity" point that flags the top 20% of predicted risk,
  and three presentation tiers built from the two thresholds.
- **Evaluation.** The plan (`configs/evaluation_plan.yaml`, [evaluation_plan.md](evaluation_plan.md))
  was committed before any test split was loaded. The test sets were evaluated once
  (`reports/evaluation/TEST_RUN.json`). The analysis covered:
  - discrimination with bootstrap CIs (Module C resamples patients);
  - threshold metrics at the validation thresholds;
  - calibration (bins, observed/expected, recalibration slope);
  - decision curves;
  - subgroups;
  - validation-to-test drops;
  - every candidate refitted for transparency.
- **Explainability.** SHAP values for the model before calibration:
  - LinearExplainer for logistic regression;
  - interventional TreeExplainer for the random forest;
  - a seeded background of TRAIN rows, global summaries on VALIDATION.

<!-- numbers: off -->

## 5 System design

```mermaid
flowchart LR
  subgraph Data["Public data (downloaded, checksummed)"]
    NH[NHANES + linked mortality]
    UCI[UCI 130-US hospitals]
  end
  subgraph Pipeline["Pipeline (scripts/, modules/, shared/)"]
    B[build datasets + manifests] --> T[train, calibrate, thresholds]
    T --> E[locked test evaluation]
    T --> X[SHAP explanations]
  end
  subgraph Release["Release"]
    Z[model bundle zip + SHA-256]
  end
  subgraph App["Docker image"]
    F[fetch + verify models] --> API[FastAPI /api/v1]
    API --> UI[React app /]
    API --> DB[(PostgreSQL / SQLite)]
  end
  NH --> B
  UCI --> B
  T --> Z --> F
  E --> API
  X --> API
```

- **Backend.** The API is a thin wrapper around the module predictors and adds no model logic:
  - individual endpoints per module, a combined A+B+C report, and CSV/XLSX batch jobs run in a
    process pool;
  - generated response examples;
  - a model registry that checks every model's hash at startup.
- **Frontend.** The React app shows:
  - a six-step assessment form and the combined report, with explanations as direction and
    share;
  - batch upload and results;
  - the evaluation dashboard.

  It keeps no patient data in browser storage.
- **Security.**
  - Rate limiting; upload checks (type, size, rows, XLSX structure).
  - Strict security headers and CSP.
  - Formula escaping in downloads.
  - No stored inputs by default, and results expire after 24 hours.
- **Deployment.** One Docker image serves the API and the frontend from the same origin. At
  start it downloads the release model bundle and verifies every hash
  ([deployment.md](deployment.md)). A public deployment shows "Public research demo — do not
  enter real patient information." on every page and in every download.

## 6 Results

All test results come from the single locked run. Thresholds are the validation thresholds,
unchanged.

### 6.1 Validation (model selection data)

<!-- numbers: reports/module_b/validation_report.md, reports/module_c/validation_report.md, reports/module_a/validation_report.md -->
| Model | Selected | Validation ROC-AUC (95% CI) | Validation PR-AUC (95% CI) | Threshold |
|---|---|---|---|---|
| A `elevated_risk` | logistic regression | 0.774 | 0.583 | 0.3045 |
| A `undiagnosed_diabetes` | logistic regression | 0.796 | 0.112 | 0.0325 |
| B `kidney_reduced` | logistic regression | 0.753 (0.705–0.801) | 0.716 (0.649–0.779) | 0.3168 |
| B `kidney` (full, research only) | logistic regression | 0.801 (0.758–0.841) | 0.788 (0.734–0.837) | 0.3147 |
| B `cardiovascular` | logistic regression | 0.739 (0.692–0.788) | 0.486 (0.420–0.591) | 0.2194 |
| B `eye` | logistic regression | 0.637 (0.571–0.697) | 0.310 (0.246–0.398) | 0.1445 |
| B `neuropathy` | logistic regression | 0.759 (0.683–0.829) | 0.535 (0.419–0.676) | 0.2905 |
| C `readmit_30d` | random forest | 0.671 (0.655–0.685) | 0.228 (0.205–0.253) | – |
<!-- numbers: off -->

The Module A validation report gives point estimates only. The Module C thresholds are listed
in 6.3.

### 6.2 Test: discrimination and validation-to-test drop

<!-- numbers: reports/evaluation/final_evaluation_report.md -->
| Model | Test n / positives | Test ROC-AUC | Test PR-AUC | Brier | Val ROC-AUC | Drop (val - test) |
|---|---|---|---|---|---|---|
| A `elevated_risk` | 4,826 / 1,474 | 0.770 (0.756-0.784) | 0.549 (0.524-0.576) | 0.1729 | 0.774 | 0.004 (-0.016 to 0.026) |
| A `undiagnosed_diabetes` | 4,826 / 128 | 0.826 (0.797-0.852) | 0.092 (0.072-0.120) | 0.0248 | 0.796 | -0.030 (-0.071 to 0.010) |
| B `kidney_reduced` (primary kidney) | 796 / 364 | 0.746 (0.711-0.781) | 0.717 (0.670-0.764) | 0.2042 | 0.753 | 0.007 (-0.050 to 0.064) |
| B `kidney` (full) | 796 / 364 | 0.801 (0.769-0.831) | 0.795 (0.756-0.832) | 0.1794 | 0.801 | -0.000 (-0.055 to 0.050) |
| B `cardiovascular` | 870 / 272 | 0.712 (0.677-0.750) | 0.506 (0.451-0.571) | 0.1914 | 0.739 | 0.027 (-0.034 to 0.089) |
| B `eye` | 867 / 175 | 0.666 (0.617-0.710) | 0.357 (0.292-0.427) | 0.1511 | 0.637 | -0.029 (-0.112 to 0.052) |
| B `neuropathy` | 219 / 69 | 0.664 (0.584-0.743) | 0.503 (0.398-0.631) | 0.1994 | 0.759 | 0.096 (-0.006 to 0.204) |
| C `readmit_30d` | 14,913 / 1,658 | 0.669 (0.653-0.686) | 0.218 (0.193-0.246) | 0.0945 | 0.671 | 0.001 (-0.022 to 0.022) |

CIs come from 1,000 bootstrap draws; Module C resamples patients. Neuropathy is the only model
flagged for a drop above 0.05. Its validation ROC-AUC (0.759) was already well above its
cross-validation mean, and its test set is small (219 rows, 69 positives). This looks like
regression from a lucky validation draw rather than a shift.

### 6.3 Test: operating points

| Model | Threshold | Sensitivity | Specificity | PPV | Flagged |
|---|---|---|---|---|---|
| A `elevated_risk` | 0.3045 | 79.8% | 60.9% | 47.3% | 51.5% |
| A `undiagnosed_diabetes` (lab-test prompt) | 0.0325 | 82.0% | 68.5% | 6.6% | 32.8% |
| B `kidney_reduced` | 0.3168 | 84.1% | 50.0% | 58.6% | 65.6% |
| B `cardiovascular` | 0.2194 | 77.6% | 52.7% | 42.7% | 56.8% |
| B `eye` | 0.1445 | 82.3% | 32.4% | 23.5% | 70.6% |
| B `neuropathy` | 0.2905 | 68.1% | 54.7% | 40.9% | 52.5% |
| C primary | 0.0806 | 81.4% | 39.2% | 14.3% | 63.1% |
| C capacity (top 20%) | 0.1604 | 36.7% | 82.7% | 21.0% | 19.5% |

- **Module A lab-test prompt.** It includes 82.0% of adults whose HbA1c was >= 6.5%, but only
  6.6% of those it flags have one. It is a prompt to test, not a diabetes prediction.
- **Module C.** Readmission prevalence is 11.1%. The primary point has a lift of 1.29, and the
  capacity point 1.89. The three presentation tiers on test:

  | Tier | Share | Observed rate |
  |---|---|---|
  | Lower risk | 36.9% | 0.056 |
  | Average risk | 43.7% | 0.114 |
  | High risk | 19.5% | 0.210 |

### 6.4 Calibration and decision curves

| Model | Observed / expected | Recalibration slope | Largest bin error (n >= 50) | Net benefit above treat-all and treat-none |
|---|---|---|---|---|
| A `elevated_risk` | 0.94 | 0.98 | 0.096 | 46 of 46 thresholds (0.05 to 0.50) |
| A `undiagnosed_diabetes` | 0.95 | 1.11 | 0.008 | 6 of 46 (0.05 to 0.10) |
| B `kidney_reduced` | 1.07 | 0.90 | 0.129 | 30 of 46 (0.21 to 0.50) |
| B `kidney` (full) | 1.01 | 0.87 | 0.104 | 34 of 46 (0.17 to 0.50) |
| B `cardiovascular` | 1.09 | 0.87 | 0.079 | 46 of 46 (0.05 to 0.50) |
| B `eye` | 0.92 | 0.93 | 0.035 | 34 of 46 (0.13 to 0.49) |
| B `neuropathy` | 1.01 | 1.09 | 0.010 | 38 of 46 (0.06 to 0.50) |
| C `readmit_30d` | 0.97 | 1.00 | 0.075 | 40 of 46 (0.05 to 0.44) |

- **Calibration flags.** No model was flagged for observed/expected or slope. The bin-error
  flags come from sparse high-risk bins.
- **Lab-test prompt.** Its net benefit is positive only at low thresholds (0.05 to 0.10). That
  fits a prompt meant to catch most cases, not a decision rule.

### 6.5 Subgroups

A subgroup was flagged when its ROC-AUC was more than 0.05 below the model's overall test
ROC-AUC and it had at least 30 positives.

| Model | Flagged subgroups (test ROC-AUC) |
|---|---|
| A `elevated_risk` | age 60+ (0.668); NH Black (0.677) |
| A `undiagnosed_diabetes` | age 60+ (0.751) |
| B `kidney_reduced` | age 40-59; Mexican American |
| B `kidney` (full) | Mexican American |
| B `cardiovascular` | age 60+ |
| B `eye` | NH Black |
| B `neuropathy` | none |
| C `readmit_30d` | age [90-100) (0.578, 49 positives) |

On validation, Module A had a gap for Mexican American participants. It did not recur on test
(ROC-AUC 0.799 for 316 participants against 0.770 overall).

### 6.6 All candidates on test

Non-selected candidates were refitted on TRAIN from their stored hyperparameters and scored
uncalibrated, for transparency only. No model was switched. Paired test differences (selected
minus best alternative by CV, ROC-AUC):

| Model | Comparison | Difference (95% CI) |
|---|---|---|
| A `elevated_risk` | LR - XGBoost | -0.0022 (-0.0072-0.0025) |
| A `undiagnosed_diabetes` | LR - LightGBM | -0.0100 (-0.0322-0.0107) |
| B `kidney_reduced` | LR - XGBoost | 0.0244 (0.0067-0.0428) |
| B `kidney` | LR - LightGBM | 0.0212 (0.0056-0.0365) |
| B `cardiovascular` | LR - XGBoost | 0.0094 (-0.0042-0.0242) |
| B `eye` | LR - XGBoost | -0.0240 (-0.0463--0.0027) |
| B `neuropathy` | LR - XGBoost | 0.0144 (-0.0335-0.0645) |
| C `readmit_30d` | random forest - XGBoost | -0.0032 (-0.0077-0.0015) |

Two results are reported but did not change anything:

- **Kidney.** Logistic regression beat the boosted models.
- **Eye.** XGBoost was ahead by a small margin. The eye model is a weak signal either way.

In Module C all five candidates scored between 0.669 and 0.672.

### 6.7 Kidney: full versus reduced model

The full model includes blood urea nitrogen (BUN) and uric acid. It scores 0.801 (0.769-0.831),
against 0.746 (0.711-0.781) for the reduced model. BUN is itself a kidney-function marker, so
part of that gain measures kidney function rather than predicting it from risk factors. As
pre-registered, the reduced model is the primary kidney result, and the full model is
research-only.

### 6.8 Blood-pressure method shift

Blood pressure was measured by auscultation in the 2011-2016 training cycles and by an
oscillometric device in the 2017-2018 test cycle. Mean diastolic pressure was higher on test:

| Module B dataset | Train DBP | Test DBP |
|---|---|---|
| Kidney | 68.99 | 73.45 |
| Cardiovascular | 68.76 | 73.59 |

The pre-registered no-BP variants did not differ materially from their parents (paired
ROC-AUC, parent minus variant):

| Parent | Difference (95% CI) |
|---|---|
| `kidney_reduced` | 0.0091 (-0.0064-0.0261) |
| `cardiovascular` | -0.0104 (-0.0217-0.0013) |

### 6.9 Pima sanity check

This is a logistic regression on age, BMI and diastolic blood pressure only. It is a sanity
check, not external validation: the label, population and prevalence differ.

| NHANES label model | ROC-AUC on Pima (729 complete cases) | ROC-AUC on the NHANES test cycle |
|---|---|---|
| HbA1c >= 5.7% | 0.736 (0.700-0.772) | 0.721 (0.706-0.736) |
| HbA1c >= 6.5% | 0.729 (0.692-0.764) | 0.754 (0.720-0.790) |

### 6.10 Exploratory survival model

The cardiovascular-death Cox model is exploratory and supports no claim. On test it had
C-index 0.853 (0.751-0.934), from 12 cardiovascular deaths among 830 participants with a median
follow-up of 24 months.
<!-- numbers: off -->

## 7 Explainability

<!-- numbers: reports/xai/xai_report.md -->
| Model | Top 5 features (mean abs SHAP, validation) | Spearman: SHAP vs permutation |
|---|---|---|
| A `elevated_risk` | Age, Race/ethnicity, HDL cholesterol, BMI, Waist-to-height ratio | 0.83 |
| A `undiagnosed_diabetes` | Age, Race/ethnicity, HDL cholesterol, Drinks per drinking day, Alcohol in the past year | 0.79 |
| B `kidney_reduced` | Age, Systolic blood pressure, HbA1c, Waist circumference, Years since diabetes diagnosis | 0.66 |
| B `kidney` (full) | BUN, Uric acid, Systolic blood pressure, HbA1c, Age | 0.78 |
| B `cardiovascular` | Age, Family income-to-poverty ratio, Diabetes treatment, Years since diabetes diagnosis, Race/ethnicity | 0.65 |
| B `eye` | Diabetes treatment, Systolic blood pressure, Years since diabetes diagnosis, Diastolic blood pressure, Sex | 0.79 |
| B `neuropathy` | Age, Diabetes treatment, Waist circumference, Sex, Race/ethnicity | 0.69 |
| C `readmit_30d` | Discharge destination, Inpatient admissions in prior year, All visits in prior year, Number of diagnoses, Age band | 0.86 |

- **Additivity.** It was checked on every explained row (tolerance 1e-4).
- **What SHAP describes.** How each model uses its inputs, not causal effects.
- **Correlated inputs.** Correlated inputs share credit, which explains most rank gaps
  between SHAP and permutation importance. Collinear blood-pressure inputs give some
  counter-intuitive signs in the logistic regressions.
- **Patient explanations.** They show the top three factors in each direction as direction and
  share of the total, never raw SHAP values. Values that were not provided are grouped
  separately, with a note that the estimate is less certain.
<!-- numbers: off -->

## 8 Discussion

On held-out data, the models ranked people moderately well and stayed well calibrated.

- **Module A.** It ranks adults by HbA1c-defined risk on a survey cycle collected years after
  its training data, and validation and test agree closely.
- **Module B.**
  - The cardiovascular and kidney associations are moderate.
  - The eye model is weak.
  - Neuropathy rests on old data and a small test set.
- **Module C.** It matches the modest discrimination usually seen for readmission. Its
  operating points trade many false alerts for sensitivity.
- **Model choice.** Across modules, gradient-boosted models gave little or no advantage over
  logistic regression on independent data.

Two design choices made these results more credible than their numbers alone suggest:

- **Fixed rules.** Selection rules were set before training and the test plan before testing,
  and selection used no test data.
- **Explicit statuses.** The predictors refuse ineligible or incomplete inputs instead of
  guessing, so the system says when it cannot help.

## 9 Limitations and ethics

- **Cross-sectional labels.** NHANES labels describe the survey visit. Modules A and B give
  associations, not forecasts of future disease. A single HbA1c is not a diagnosis.
- **Temporal and external validity.**
  - The test sets are later cycles of the same survey (A, B) or held-out patients of the same
    1999-2008 hospital database (C).
  - Neuropathy is tested on its own 1999-2004 years.
  - None of this is external validation in a different health system.
- **Measurement changes.** The blood-pressure method changed between training and test. The
  HbA1c instrument changed during the 2021-2023 cycle, and the stored data cannot identify
  which instrument measured a sample.
- **Subgroups.** Discrimination was lower for older adults and in some race/ethnicity groups
  (section 6.5). A deployment would need to check them again.
- **Old data in Module C.** The data use ICD-9 coding from 1999-2008. ICD-10 inputs are
  mapped at chapter level, an approximation.
- **Privacy and use.**
  - The public demo is for fictional data only.
  - Inputs are not stored by default, and logs hold no field values.
  - No output should inform diagnosis, treatment or discharge decisions.
- **Data terms.** NHANES and the linked mortality files fall under the NCHS data use
  restrictions; UCI data under CC BY 4.0 ([DATA_LICENSES.md](../DATA_LICENSES.md)).

## 10 Conclusion and future work

GlucoGuard AI shows an end-to-end, leakage-controlled and reproducible pipeline: from public data
to calibrated, explained estimates, served through an API and a web dashboard with explicit
eligibility rules. Its estimates are research outputs. Future work:

- **Richer clinical data.** Longitudinal hospital and research cohorts: MIMIC-IV, ACCORD (via
  BioLINCC) and UK Biobank, all requiring credentialed access. They would turn Module B's
  associations into forecasts of future complications and give Module C current, ICD-10-coded
  data.
- **Prospective validation.** A temporally separate study with clinical outcomes, plus
  subgroup-specific calibration checks, before any clinical use.
- **Methods.** Survey-design-based uncertainty for NHANES metrics, and a new pre-registration
  for boosted models with better early stopping (Module B).

## References

See [references.md](references.md):

- Strack et al. (2014);
- Clore et al. (2014);
- Smith et al. (1988);
- Inker et al. (2021);
- Lundberg and Lee (2017);
- NCHS NHANES data;
- NCHS Public-use Linked Mortality Files (2019).

## Appendix A: decision log

The dated decisions log in [CLAUDE.md](../CLAUDE.md) records every choice with its reason. The
main ones:

- the Module B data source;
- the HbA1c-only Module A labels;
- the excluded inputs;
- the pre-registered selection, calibration and threshold rules of each module;
- the Module C presentation tiers;
- the reduced kidney model as the primary kidney result;
- the single locked test run;
- the explanation design;
- the API, privacy and security design;
- the deployment choices.

## Appendix B: deviations from the plan

<!-- numbers: reports/evaluation/final_evaluation_report.md -->
- **Survival events.** The survival model was scored on 12 cardiovascular deaths, not 13. Two
  rows with zero or missing follow-up were removed by the training cleaning rule, one of them a
  death.
- **HbA1c instrument.** The instrument period could not be identified, so the HbA1c
  distribution was compared instead:

  | Measure | Validation | Test |
  |---|---|---|
  | Mean HbA1c | 5.55% | 5.50% |
  | Share >= 5.7% | 32.9% | 30.5% |

- **Survival calibration.** No 5-year calibration was possible, because the 2017-2018 follow-up
  ends on 2019-12-31.
- **Deployment (Phase 12).** The Hugging Face Space blocks outbound PostgreSQL. It therefore
  uses SQLite inside the container and migrates at start, which is the only way to run a fresh
  database there ([deployment.md](deployment.md)). Everywhere else the migration is a one-off
  step.

No deviation changed a model, threshold or plan item.
<!-- numbers: off -->

## Appendix C: reproducibility

<!-- numbers: reports/reproducibility/verify_result.json, reports/deploy/runtime_local.json -->
`scripts/verify_reproducibility.py` rebuilt the datasets from raw data in a scratch copy and
retrained one selected model per module. Results:

- all three `SPLITS.json` manifests identical;
- byte-identical model files and identical metadata;
- largest validation-probability difference 0.0 over 3,457 / 451 / 14,911 rows;
- an untouched test-evaluation lock (11 model hashes, 8 test-file hashes);
- total time 1707.7 s.

Every step, with timings, is in [reproduce.md](reproduce.md).

With the real models, the deployed image's file set starts in 4.47 s. It idles at 365.9 MiB,
and peaks at 791.9 MiB during a 1,000-row batch ([deployment.md](deployment.md)).
<!-- numbers: off -->
