# GlucoGuard AI - Phase 07 final test evaluation

> **Research prototype - not a clinical diagnosis tool.** These are results on held-out research data. They are not diagnostic accuracy, and they do not show that any model improves care.

- **Run:** 1 (completed), started 2026-12-05T18:56:50+00:00; git commit `02f758aec9f84c7d63d187e7cde7da0e99357ce7`.
- **Plan:** `configs/evaluation_plan.yaml` (sha256 `631724c2578b420ed8c0c8bf8446e0887bcbcfb92ead131b52c77b985c38422e`), pre-registered before any test split was loaded; see documentation/evaluation_plan.md.
- **Lock:** reports/evaluation/TEST_RUN.json records the hash of every test split and model file read in this run.
- **Rules:** saved models only (never retrained), thresholds from validation applied unchanged; no retuning, threshold change or model switch after seeing these results.

## Headline results

Held-out test sets, 95% bootstrap CIs; operating points are the thresholds fixed on validation. PPV and the share flagged depend on the prevalence in each test set. Details, subgroups and calibration follow below.

- **Module A - elevated HbA1c (>= 5.7%)** (`module_a.elevated_risk`): test ROC-AUC 0.770 (0.756-0.784); primary threshold 0.3045: sensitivity 79.8%, specificity 60.9%, PPV 47.3%, flags 51.5%. *What it means:* Survey answers and body measurements rank adults without diagnosed diabetes by how likely a single HbA1c is >= 5.7%: 79.8% of such adults were flagged, and 47.3% of flagged adults had one (prevalence 30.5%). *What it does not mean:* It does not diagnose prediabetes or predict future diabetes: the label is one HbA1c measurement in cross-sectional survey data.
- **Module A - lab-test suggestion (HbA1c >= 6.5%)** (`module_a.undiagnosed_diabetes`): test ROC-AUC 0.826 (0.797-0.852); primary threshold 0.0325: sensitivity 82.0%, specificity 68.5%, PPV 6.6%, flags 32.8%. *What it means:* As a prompt to consider an HbA1c or fasting glucose test, it flags 32.8% of adults and includes 82.0% of those whose HbA1c was >= 6.5%. *What it does not mean:* It is not a diabetes prediction: only 6.6% of flagged adults had an HbA1c in that range.
- **Module B - kidney disease indicator (reduced model, no BUN / uric acid)** (`module_b.kidney_reduced`): test ROC-AUC 0.746 (0.711-0.781); primary threshold 0.3168: sensitivity 84.1%, specificity 50.0%, PPV 58.6%, flags 65.6%. *What it means:* Among adults with diagnosed diabetes, the profile is associated with ACR >= 30 mg/g or eGFR < 60 at the same visit: 84.1% of those with the indicator were flagged, PPV 58.6%. The full model with BUN scores 0.801 (0.769-0.831) but partly measures kidney function itself. *What it does not mean:* It is a cross-sectional association, not a forecast of kidney disease, and no substitute for ACR / eGFR testing.
- **Module B - cardiovascular disease (self-reported)** (`module_b.cardiovascular`): test ROC-AUC 0.712 (0.677-0.750); primary threshold 0.2194: sensitivity 77.6%, specificity 52.7%, PPV 42.7%, flags 56.8%. *What it means:* The profile is associated with a self-reported history of cardiovascular disease: 77.6% of those reporting it were flagged, PPV 42.7%. *What it does not mean:* It does not predict future cardiovascular events; the label is a history reported at the survey visit.
- **Module B - retinopathy (self-reported)** (`module_b.eye`): test ROC-AUC 0.666 (0.617-0.710); primary threshold 0.1445: sensitivity 82.3%, specificity 32.4%, PPV 23.5%, flags 70.6%. *What it means:* A weak association: flagging 70.6% of patients includes 82.3% of those reporting retinopathy, with PPV 23.5%. *What it does not mean:* It cannot stand in for an eye examination, and the signal is weak.
- **Module B - peripheral neuropathy (monofilament, 1999-2004)** (`module_b.neuropathy`): test ROC-AUC 0.664 (0.584-0.743); primary threshold 0.2905: sensitivity 68.1%, specificity 54.7%, PPV 40.9%, flags 52.5%. *What it means:* On a held-out split of the same 1999-2004 survey years, 68.1% of those with an insensate site were flagged, PPV 40.9%. The CI is wide and the validation-to-test drop (0.096) was flagged. *What it does not mean:* It is not a test on a later period and no substitute for a foot examination.
- **Module C - 30-day readmission** (`module_c.readmit_30d`): test ROC-AUC 0.669 (0.653-0.686); primary threshold 0.0806: sensitivity 81.4%, specificity 39.2%, PPV 14.3%, flags 63.1%; capacity threshold 0.1604: sensitivity 36.7%, specificity 82.7%, PPV 21.0%, flags 19.5%. *What it means:* Among discharged inpatients with diabetes (prevalence 11.1%), the primary point flags 63.1% and includes 81.4% of readmissions (PPV 14.3%, lift 1.29); the capacity point flags 19.5% and includes 36.7% (PPV 21.0%, lift 1.89). *What it does not mean:* Ranking is modest and comes from the same hospital network and years (1999-2008); it is not a basis for discharge or care decisions.

## Summary: every evaluated model on its test set

ROC-AUC and PR-AUC with 95% bootstrap CIs (1,000 draws; Module C resamples patients). Drop = validation minus test (positive = worse on test), CI from independent bootstraps. Flags use the pre-registered rules in configs/evaluation_plan.yaml.

| Model | Role | Selected | Test n / positives | Test ROC-AUC | Test PR-AUC | Brier | Val ROC-AUC | ROC-AUC drop | Flags |
|---|---|---|---|---|---|---|---|---|---|
| `module_a.elevated_risk` | primary | logistic_regression | 4,826 / 1,474 | 0.770 (0.756-0.784) | 0.549 (0.524-0.576) | 0.1729 | 0.774 | 0.004 (-0.016 to 0.026) | calibration, 2 subgroup(s) |
| `module_a.undiagnosed_diabetes` | drives the recommend_lab_test flag; a prompt to test, not a diabetes prediction | logistic_regression | 4,826 / 128 | 0.826 (0.797-0.852) | 0.092 (0.072-0.120) | 0.0248 | 0.796 | -0.030 (-0.071 to 0.010) | 1 subgroup(s) |
| `module_b.kidney_reduced` | primary_kidney | logistic_regression | 796 / 364 | 0.746 (0.711-0.781) | 0.717 (0.670-0.764) | 0.2042 | 0.753 | 0.007 (-0.050 to 0.064) | calibration, 2 subgroup(s) |
| `module_b.kidney` | secondary_kidney | logistic_regression | 796 / 364 | 0.801 (0.769-0.831) | 0.795 (0.756-0.832) | 0.1794 | 0.801 | -0.000 (-0.055 to 0.050) | calibration, 1 subgroup(s) |
| `module_b.cardiovascular` | primary | logistic_regression | 870 / 272 | 0.712 (0.677-0.750) | 0.506 (0.451-0.571) | 0.1914 | 0.739 | 0.027 (-0.034 to 0.089) | calibration, 1 subgroup(s) |
| `module_b.eye` | primary | logistic_regression | 867 / 175 | 0.666 (0.617-0.710) | 0.357 (0.292-0.427) | 0.1511 | 0.637 | -0.029 (-0.112 to 0.052) | 1 subgroup(s) |
| `module_b.neuropathy` | primary | logistic_regression | 219 / 69 | 0.664 (0.584-0.743) | 0.503 (0.398-0.631) | 0.1994 | 0.759 | 0.096 (-0.006 to 0.204) | ROC-AUC drop > 0.05 |
| `module_b.kidney_reduced_no_bp` | no_bp_variant | logistic_regression | 796 / 364 | 0.737 (0.702-0.771) | 0.707 (0.659-0.756) | 0.2078 | 0.733 | -0.004 (-0.065 to 0.056) | calibration, 2 subgroup(s) |
| `module_b.cardiovascular_no_bp` | no_bp_variant | logistic_regression | 870 / 272 | 0.723 (0.688-0.759) | 0.506 (0.454-0.575) | 0.1887 | 0.739 | 0.016 (-0.043 to 0.077) | calibration, 1 subgroup(s) |
| `module_c.readmit_30d` | primary | random_forest | 14,913 / 1,658 | 0.669 (0.653-0.686) | 0.218 (0.193-0.246) | 0.0945 | 0.671 | 0.001 (-0.022 to 0.022) | calibration, 1 subgroup(s) |

## Deviations from the pre-registered plan

Documented after the run. None of them changed a model, threshold or plan item, and none was acted on by re-running.

- **Survival scored on 12 cardiovascular deaths, not 13.** The plan stated the test event count from the split manifest. The test manifest (SPLITS.json) lists 832 rows with 13 deaths; 2 rows with zero or missing follow-up were removed by the cleaning rule the model was trained with, 1 of them a death. The C-index uses n = 830. The model is exploratory and supports no claim.
- **HbA1c instrument period not identifiable.** The HbA1c instrument changed during the 2021-2023 test cycle (Tosoh G8 to Bio-Rad D-100), and the dataset card asks for label consistency across the change to be checked. No stored column records which instrument measured a sample, and the test set is a single cycle, so, as recorded in the plan before the run, the HbA1c distribution was compared between validation and test instead (context only; it cannot separate the instrument change from population differences): mean 5.55% on validation vs 5.50% on test; share >= 5.7% 32.9% vs 30.5%; share >= 6.5% 4.0% vs 2.7%.
- **No 5-year survival calibration.** Follow-up of the 2017-2018 cycle ends 2019-12-31: median 24 months (Q1 17, Q3 30), shorter than the 60-month horizon, so calibration at 60 months was not evaluated (also recorded in the plan before the run).

## Module A - early detection (NHANES 2021-2023 test cycle)

### `module_a.elevated_risk` - elevated_risk

Selected model: logistic_regression (isotonic calibration), version `module_a-elevated_risk-logistic_regression-a0a207135d`. Role: primary.

Validation reproduced from the saved model: ROC-AUC 0.774426 (stored 0.774426).

Test: n = 4,826, positives = 1,474 (prevalence 30.5%). ROC-AUC 0.770 (0.756-0.784); PR-AUC 0.549 (0.524-0.576); Brier 0.1729.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.3045 | 0.798 (0.777-0.820) | 0.609 (0.592-0.626) | 0.473 (0.452-0.492) | 0.873 (0.859-0.887) | 0.594 | 0.667 | 51.5% | - | TP 1,176 / FP 1,311 / FN 298 / TN 2,041 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7744 | 0.7702 | 0.0042 | -0.0162 to 0.0264 |
| pr_auc | 0.5833 | 0.5489 | 0.0344 | -0.0055 to 0.0730 |
| brier | 0.1768 | 0.1729 | 0.0040 | -0.0042 to 0.0128 |
| sensitivity | 0.8012 | 0.7978 | 0.0034 | -0.0250 to 0.0348 |
| specificity | 0.6159 | 0.6089 | 0.0071 | -0.0181 to 0.0327 |
| ppv | 0.5055 | 0.4729 | 0.0327 | 0.0033 to 0.0641 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.305 vs mean predicted 0.324 (in-the-large -0.019, observed/expected 0.94); recalibration intercept -0.11, slope 0.98; largest bin error 0.096 (bins with n >= 50).

Calibration flags: max bin error 0.096 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 1,046 | 0.050 | 0.042 | -0.008 |
| 0.1-0.2 | 801 | 0.175 | 0.157 | -0.018 |
| 0.2-0.3 | 492 | 0.271 | 0.260 | -0.011 |
| 0.3-0.4 | 613 | 0.357 | 0.334 | -0.022 |
| 0.4-0.5 | 496 | 0.416 | 0.413 | -0.003 |
| 0.5-0.6 | 684 | 0.533 | 0.478 | -0.055 |
| 0.6-0.7 | 622 | 0.635 | 0.624 | -0.011 |
| 0.7-0.8 | 62 | 0.758 | 0.661 | -0.096 |
| 0.8-0.9 | 10 | 0.807 | 1.000 | 0.193 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 46 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.2715 | 0.2689 | 0 |
| 0.10 | 0.2422 | 0.2283 | 0 |
| 0.15 | 0.2115 | 0.1829 | 0 |
| 0.20 | 0.1834 | 0.1318 | 0 |
| 0.30 | 0.1273 | 0.0078 | 0 |
| 0.40 | 0.0765 | -0.1576 | 0 |
| 0.50 | 0.0319 | -0.3891 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=60+`, `RIDRETH3=nh_black`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 2,679 | 798 | 29.8% | 0.785 | 0.552 | 0.314 | 0.298 | 0.794 | 0.484 |  |
| RIAGENDR | male | 2,147 | 676 | 31.5% | 0.752 | 0.546 | 0.338 | 0.315 | 0.802 | 0.460 |  |
| age_group | 20-39 | 1,369 | 161 | 11.8% | 0.780 | 0.314 | 0.122 | 0.118 | 0.286 | 0.359 |  |
| age_group | 40-59 | 1,418 | 438 | 30.9% | 0.762 | 0.551 | 0.323 | 0.309 | 0.774 | 0.476 |  |
| age_group | 60+ | 2,039 | 875 | 42.9% | 0.668 | 0.576 | 0.461 | 0.429 | 0.904 | 0.480 | **flagged** |
| RIDRETH3 | mexican_american | 316 | 120 | 38.0% | 0.799 | 0.716 | 0.330 | 0.380 | 0.775 | 0.567 |  |
| RIDRETH3 | nh_asian | 269 | 87 | 32.3% | 0.778 | 0.565 | 0.359 | 0.323 | 0.874 | 0.487 |  |
| RIDRETH3 | nh_black | 529 | 240 | 45.4% | 0.677 | 0.612 | 0.459 | 0.454 | 0.863 | 0.540 | **flagged** |
| RIDRETH3 | nh_white | 2,938 | 784 | 26.7% | 0.778 | 0.494 | 0.296 | 0.267 | 0.790 | 0.442 |  |
| RIDRETH3 | other_hispanic | 482 | 148 | 30.7% | 0.777 | 0.587 | 0.321 | 0.307 | 0.770 | 0.483 |  |
| RIDRETH3 | other_multi | 292 | 95 | 32.5% | 0.728 | 0.561 | 0.331 | 0.325 | 0.705 | 0.450 |  |
| bp_method | Missing | 155 | 57 | 36.8% | 0.780 | 0.594 | 0.333 | 0.368 | 0.807 | 0.561 |  |
| bp_method | oscillometric | 4,671 | 1,417 | 30.3% | 0.770 | 0.548 | 0.324 | 0.303 | 0.797 | 0.470 |  |

**False positives / negatives** at the primary threshold (0.3045): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | BMXHT | BMXWT |
|---|---|---|---|---|---|---|---|---|
| TP | 1,176 | 0.526 | 63.38 | 2.75 | 32.06 | 107.19 | 165.37 | 87.99 |
| FP | 1,311 | 0.474 | 62.63 | 2.95 | 30.99 | 104.62 | 166.02 | 85.76 |
| TN | 2,041 | 0.130 | 40.49 | 3.23 | 26.71 | 92.08 | 168.66 | 76.31 |
| FN | 298 | 0.202 | 46.90 | 3.01 | 27.48 | 95.42 | 167.63 | 77.58 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.7851 | 0.7795 | yes | 0.773 (0.760-0.788) | 0.569 (0.540-0.599) | 0.1954 |
| **logistic_regression** (selected) | 0.7838 | 0.7749 | yes | 0.771 (0.757-0.785) | 0.560 (0.533-0.589) | 0.1959 |
| random_forest | 0.7778 | 0.7747 | yes | 0.766 (0.752-0.781) | 0.557 (0.530-0.586) | 0.1961 |
| xgboost | 0.7855 | 0.7803 | yes | 0.773 (0.759-0.788) | 0.565 (0.537-0.595) | 0.1948 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC -0.0022 (-0.0072-0.0025), PR-AUC -0.0055 (-0.0181-0.0048). Reported only; it does not change the selected model.

Figures: [module_a__elevated_risk_roc_pr.html](figures/module_a__elevated_risk_roc_pr.html), [module_a__elevated_risk_calibration.html](figures/module_a__elevated_risk_calibration.html), [module_a__elevated_risk_decision_curve.html](figures/module_a__elevated_risk_decision_curve.html), [module_a__elevated_risk_subgroups.html](figures/module_a__elevated_risk_subgroups.html)

### `module_a.undiagnosed_diabetes` - undiagnosed_diabetes

Selected model: logistic_regression (isotonic calibration), version `module_a-undiagnosed_diabetes-logistic_regression-a0a207135d`. Role: drives the recommend_lab_test flag; a prompt to test, not a diabetes prediction.

Validation reproduced from the saved model: ROC-AUC 0.796416 (stored 0.796416).

Test: n = 4,826, positives = 128 (prevalence 2.7%). ROC-AUC 0.826 (0.797-0.852); PR-AUC 0.092 (0.072-0.120); Brier 0.0248.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.0325 | 0.820 (0.752-0.881) | 0.685 (0.671-0.698) | 0.066 (0.055-0.079) | 0.993 (0.990-0.995) | 0.123 | 0.689 | 32.8% | - | TP 105 / FP 1,480 / FN 23 / TN 3,218 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7964 | 0.8260 | -0.0296 | -0.0709 to 0.0097 |
| pr_auc | 0.1118 | 0.0916 | 0.0202 | -0.0175 to 0.0619 |
| brier | 0.0364 | 0.0248 | 0.0116 | 0.0052 to 0.0187 |
| sensitivity | 0.8029 | 0.8203 | -0.0174 | -0.1071 to 0.0798 |
| specificity | 0.6322 | 0.6850 | -0.0527 | -0.0740 to -0.0321 |
| ppv | 0.0826 | 0.0662 | 0.0164 | -0.0031 to 0.0368 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.027 vs mean predicted 0.028 (in-the-large -0.001, observed/expected 0.95); recalibration intercept -0.06, slope 1.11; largest bin error 0.008 (bins with n >= 50).

Calibration flags: none.

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 4,572 | 0.022 | 0.021 | -0.002 |
| 0.1-0.2 | 248 | 0.125 | 0.133 | 0.008 |
| 0.2-0.3 | 6 | 0.232 | 0.000 | -0.232 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 6 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.10).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.0067 | -0.0247 | 0 |
| 0.10 | 0.0017 | -0.0816 | 0 |
| 0.15 | -0.0009 | -0.1453 | 0 |
| 0.20 | -0.0003 | -0.2168 | 0 |
| 0.30 | 0.0000 | -0.3907 | 0 |
| 0.40 | 0.0000 | -0.6225 | 0 |
| 0.50 | 0.0000 | -0.9470 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=60+`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 2,679 | 61 | 2.3% | 0.820 | 0.085 | 0.025 | 0.023 | 0.738 | 0.057 |  |
| RIAGENDR | male | 2,147 | 67 | 3.1% | 0.828 | 0.107 | 0.031 | 0.031 | 0.896 | 0.075 |  |
| age_group | 20-39 | 1,369 | 13 | 0.9% | 0.927 | 0.110 | 0.009 | 0.009 | 0.769 | 0.093 | < 30 positives |
| age_group | 40-59 | 1,418 | 40 | 2.8% | 0.823 | 0.099 | 0.031 | 0.028 | 0.850 | 0.066 |  |
| age_group | 60+ | 2,039 | 75 | 3.7% | 0.751 | 0.092 | 0.039 | 0.037 | 0.813 | 0.063 | **flagged** |
| RIDRETH3 | mexican_american | 316 | 19 | 6.0% | 0.830 | 0.214 | 0.034 | 0.060 | 0.947 | 0.141 | < 30 positives |
| RIDRETH3 | nh_asian | 269 | 7 | 2.6% | 0.849 | 0.211 | 0.040 | 0.026 | 1.000 | 0.052 | < 30 positives |
| RIDRETH3 | nh_black | 529 | 26 | 4.9% | 0.727 | 0.098 | 0.049 | 0.049 | 0.885 | 0.078 | < 30 positives |
| RIDRETH3 | nh_white | 2,938 | 64 | 2.2% | 0.839 | 0.098 | 0.021 | 0.022 | 0.734 | 0.064 |  |
| RIDRETH3 | other_hispanic | 482 | 9 | 1.9% | 0.821 | 0.077 | 0.032 | 0.019 | 0.889 | 0.044 | < 30 positives |
| RIDRETH3 | other_multi | 292 | 3 | 1.0% | 0.822 | 0.042 | 0.033 | 0.010 | 0.667 | 0.018 | < 30 positives |
| bp_method | Missing | 155 | 7 | 4.5% | 0.851 | 0.159 | 0.044 | 0.045 | 1.000 | 0.092 | < 30 positives |
| bp_method | oscillometric | 4,671 | 121 | 2.6% | 0.824 | 0.088 | 0.027 | 0.026 | 0.810 | 0.065 |  |

**False positives / negatives** at the primary threshold (0.0325): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | BMXHT | BMXWT |
|---|---|---|---|---|---|---|---|---|
| TP | 105 | 0.078 | 60.51 | 2.39 | 34.80 | 114.16 | 165.53 | 95.67 |
| FP | 1,480 | 0.066 | 61.65 | 2.59 | 33.50 | 110.87 | 166.10 | 92.81 |
| TN | 3,218 | 0.009 | 47.93 | 3.25 | 27.08 | 93.63 | 167.57 | 76.28 |
| FN | 23 | 0.021 | 61.13 | 3.06 | 29.78 | 105.49 | 167.08 | 83.47 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = pr_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.1165 | 0.7984 | yes | 0.836 (0.806-0.867) | 0.121 (0.091-0.169) | 0.0455 |
| **logistic_regression** (selected) | 0.1129 | 0.7985 | yes | 0.826 (0.796-0.853) | 0.097 (0.076-0.130) | 0.1623 |
| random_forest | 0.1113 | 0.7952 | yes | 0.823 (0.792-0.851) | 0.113 (0.082-0.159) | 0.0604 |
| xgboost | 0.1142 | 0.7965 | yes | 0.844 (0.817-0.869) | 0.121 (0.093-0.163) | 0.1384 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`lightgbm`), uncalibrated: ROC-AUC -0.0100 (-0.0322-0.0107), PR-AUC -0.0246 (-0.0592--0.0013). Reported only; it does not change the selected model.

Figures: [module_a__undiagnosed_diabetes_roc_pr.html](figures/module_a__undiagnosed_diabetes_roc_pr.html), [module_a__undiagnosed_diabetes_calibration.html](figures/module_a__undiagnosed_diabetes_calibration.html), [module_a__undiagnosed_diabetes_decision_curve.html](figures/module_a__undiagnosed_diabetes_decision_curve.html), [module_a__undiagnosed_diabetes_subgroups.html](figures/module_a__undiagnosed_diabetes_subgroups.html)

### Module A extras

**Survey-weighted (WTMEC2YR) vs unweighted, test.** Weighted values are population point estimates; design-based CIs are not computed.

| Model | Metric | Unweighted | Weighted |
|---|---|---|---|
| elevated_risk | roc_auc | 0.7702 | 0.7858 |
| elevated_risk | pr_auc | 0.5489 | 0.5282 |
| elevated_risk | brier | 0.1729 | 0.1573 |
| elevated_risk | prevalence | 0.3054 | 0.2672 |
| elevated_risk | sensitivity | 0.7978 | 0.7399 |
| elevated_risk | specificity | 0.6089 | 0.6880 |
| elevated_risk | ppv | 0.4729 | 0.4638 |
| elevated_risk | npv | 0.8726 | 0.8789 |
| elevated_risk | flagged_share | 0.5153 | 0.4264 |
| undiagnosed_diabetes | roc_auc | 0.8260 | 0.8646 |
| undiagnosed_diabetes | pr_auc | 0.0916 | 0.1057 |
| undiagnosed_diabetes | brier | 0.0248 | 0.0211 |
| undiagnosed_diabetes | prevalence | 0.0265 | 0.0227 |
| undiagnosed_diabetes | sensitivity | 0.8203 | 0.8420 |
| undiagnosed_diabetes | specificity | 0.6850 | 0.7384 |
| undiagnosed_diabetes | ppv | 0.0662 | 0.0695 |
| undiagnosed_diabetes | npv | 0.9929 | 0.9951 |
| undiagnosed_diabetes | flagged_share | 0.3284 | 0.2747 |

**FPG sensitivity labels (fasting subsample only; HbA1c-or-FPG definitions).**

| Model | Label | n | Positives | ROC-AUC | PR-AUC | Sensitivity | Specificity | PPV |
|---|---|---|---|---|---|---|---|---|
| elevated_risk | elevated_risk_fpg | 2,686 | 1,582 | 0.739 (0.719-0.758) | 0.775 (0.752-0.797) | 0.661 | 0.690 | 0.754 |
| undiagnosed_diabetes | undiagnosed_diabetes_fpg | 2,686 | 156 | 0.797 (0.764-0.828) | 0.168 (0.136-0.208) | 0.782 | 0.709 | 0.142 |

**HbA1c instrument period.** instrument / lab method not identifiable from stored columns; context only.

| Split | n | Mean HbA1c | Share >= 5.7% | Share >= 6.5% |
|---|---|---|---|---|
| validation | 3,457 | 5.55 | 32.9% | 4.0% |
| test | 4,826 | 5.50 | 30.5% | 2.7% |

**BP method, TRAIN vs TEST** (SBP / DBP mean ± SD, mmHg):

| Split | BP method | n | Share | SBP | DBP |
|---|---|---|---|---|---|
| train | Missing | 746 | 5.4% | n/a ± n/a | n/a ± n/a |
| train | auscultatory | 10,211 | 73.8% | 122.9 ± 17.7 | 70.8 ± 11.3 |
| train | oscillometric | 2,870 | 20.8% | 124.5 ± 19.0 | 75.1 ± 11.4 |
| test | Missing | 155 | 3.2% | n/a ± n/a | n/a ± n/a |
| test | oscillometric | 4,671 | 96.8% | 122.1 ± 17.6 | 75.0 ± 10.8 |

**Validation limitations re-checked on test.**

| Model | Mexican American ROC-AUC | Worst calibration bin (n >= 50) | Age top-coded (80) | Would be insufficient_data |
|---|---|---|---|---|
| elevated_risk | 0.799 (n 316, pos 120; overall 0.770) | 0.096 in 0.7-0.8 | 5.1% | 3.7% |
| undiagnosed_diabetes | 0.830 (n 316, pos 19; overall 0.826) | 0.008 in 0.1-0.2 | 5.1% | 3.7% |

**Pima check - LIMITED SANITY CHECK - not an external validation.** A logistic regression on RIDAGEYR, BMXBMI, dbp_mean only, tuned on TRAIN; one per NHANES label; scored against the NHANES label on the test cycle and against Pima `Outcome` (OGTT diabetes). Pima complete cases 729 of 768 (251 positive). Discrimination only; the label, population and prevalence differ, so calibration is not comparable.

| NHANES label | Scored on | n | Positives | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|
| elevated_risk | nhanes_test | 4,826 | 1,474 | 0.721 (0.706-0.736) | 0.482 (0.457-0.510) |
| elevated_risk | nhanes_test_women | 2,679 | 798 | 0.738 (0.720-0.758) | 0.485 (0.456-0.525) |
| elevated_risk | pima | 729 | 251 | 0.736 (0.700-0.772) | 0.536 (0.479-0.606) |
| undiagnosed_diabetes | nhanes_test | 4,826 | 128 | 0.754 (0.720-0.790) | 0.062 (0.049-0.084) |
| undiagnosed_diabetes | nhanes_test_women | 2,679 | 61 | 0.744 (0.692-0.795) | 0.051 (0.036-0.074) |
| undiagnosed_diabetes | pima | 729 | 251 | 0.729 (0.692-0.764) | 0.544 (0.482-0.612) |

**What this does and does not show.** It shows how well a screening estimate built from survey answers and body measurements ranks participants by HbA1c-defined risk in a later NHANES cycle (2021-2023) that played no part in training, tuning or threshold choice. It does not show diagnostic accuracy: the label is a single HbA1c measurement, not a clinical diagnosis. NHANES is cross-sectional, so nothing here validates future risk. The test cycle is one time period from the same survey programme, not a different health system; the Pima check uses three shared variables only and is a sanity check, not external validation. Survey-weighted numbers are point estimates without design-based uncertainty.

## Module B - complications (NHANES 2017-2018 test cycle; neuropathy 1999-2004)

### `module_b.kidney_reduced` - kidney_disease

Selected model: logistic_regression (sigmoid calibration), version `module_b-kidney_reduced-logistic_regression-bb00641fc1`. Role: primary_kidney. without BUN and uric acid; the primary kidney result (pre-registered 2026-12-05)

Validation reproduced from the saved model: ROC-AUC 0.752853 (stored 0.752853).

Test: n = 796, positives = 364 (prevalence 45.7%). ROC-AUC 0.746 (0.711-0.781); PR-AUC 0.717 (0.670-0.764); Brier 0.2042.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.3168 | 0.841 (0.803-0.877) | 0.500 (0.454-0.549) | 0.586 (0.546-0.624) | 0.788 (0.741-0.833) | 0.691 | 0.656 | 65.6% | - | TP 306 / FP 216 / FN 58 / TN 216 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7529 | 0.7460 | 0.0069 | -0.0497 to 0.0639 |
| pr_auc | 0.7164 | 0.7168 | -0.0004 | -0.0843 to 0.0798 |
| brier | 0.1972 | 0.2042 | -0.0070 | -0.0296 to 0.0145 |
| sensitivity | 0.8011 | 0.8407 | -0.0395 | -0.1085 to 0.0235 |
| specificity | 0.5190 | 0.5000 | 0.0190 | -0.0628 to 0.1013 |
| ppv | 0.5529 | 0.5862 | -0.0333 | -0.1072 to 0.0382 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.457 vs mean predicted 0.426 (in-the-large 0.032, observed/expected 1.07); recalibration intercept 0.16, slope 0.90; largest bin error 0.129 (bins with n >= 50).

Calibration flags: max bin error 0.129 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 45 | 0.072 | 0.178 | 0.106 |
| 0.1-0.2 | 92 | 0.156 | 0.228 | 0.072 |
| 0.2-0.3 | 123 | 0.252 | 0.211 | -0.040 |
| 0.3-0.4 | 121 | 0.348 | 0.388 | 0.040 |
| 0.4-0.5 | 129 | 0.447 | 0.481 | 0.033 |
| 0.5-0.6 | 105 | 0.544 | 0.619 | 0.075 |
| 0.6-0.7 | 81 | 0.648 | 0.580 | -0.068 |
| 0.7-0.8 | 56 | 0.746 | 0.875 | 0.129 |
| 0.8-0.9 | 27 | 0.833 | 0.852 | 0.019 |
| 0.9-1.0 | 17 | 0.965 | 0.941 | -0.024 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 30 of 46 thresholds between 0.05 and 0.50 (from 0.21 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.4265 | 0.4287 | 0 |
| 0.10 | 0.3921 | 0.3970 | 0 |
| 0.15 | 0.3550 | 0.3615 | 0 |
| 0.20 | 0.3191 | 0.3216 | 0 |
| 0.30 | 0.2660 | 0.2247 | 0 |
| 0.40 | 0.2010 | 0.0955 | 0 |
| 0.50 | 0.1432 | -0.0854 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=40-59`, `race=mexican_american`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 350 | 146 | 41.7% | 0.774 | 0.712 | 0.419 | 0.417 | 0.863 | 0.573 |  |
| RIAGENDR | male | 446 | 218 | 48.9% | 0.721 | 0.725 | 0.431 | 0.489 | 0.826 | 0.596 |  |
| age_group | 20-39 | 33 | 8 | 24.2% | 0.350 | 0.243 | 0.159 | 0.242 | 0.125 | 0.200 | < 30 positives |
| age_group | 40-59 | 215 | 67 | 31.2% | 0.693 | 0.518 | 0.288 | 0.312 | 0.582 | 0.494 | **flagged** |
| age_group | 60+ | 548 | 289 | 52.7% | 0.741 | 0.758 | 0.496 | 0.527 | 0.920 | 0.607 |  |
| race | mexican_american | 119 | 50 | 42.0% | 0.649 | 0.660 | 0.363 | 0.420 | 0.680 | 0.515 | **flagged** |
| race | nh_asian | 107 | 37 | 34.6% | 0.748 | 0.636 | 0.288 | 0.346 | 0.622 | 0.548 |  |
| race | nh_black | 183 | 94 | 51.4% | 0.820 | 0.820 | 0.487 | 0.514 | 0.947 | 0.636 |  |
| race | nh_white | 271 | 132 | 48.7% | 0.727 | 0.707 | 0.473 | 0.487 | 0.902 | 0.589 |  |
| race | other_hispanic | 71 | 28 | 39.4% | 0.777 | 0.727 | 0.409 | 0.394 | 0.857 | 0.571 | < 30 positives |
| race | other_multi | 45 | 23 | 51.1% | 0.577 | 0.584 | 0.410 | 0.511 | 0.739 | 0.567 | < 30 positives |

**False positives / negatives** at the primary threshold (0.3168): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | sbp_mean | dbp_mean |
|---|---|---|---|---|---|---|---|---|
| TP | 306 | 0.590 | 69.25 | 2.21 | 32.58 | 111.30 | 140.06 | 73.24 |
| FP | 216 | 0.488 | 66.10 | 2.13 | 32.38 | 110.99 | 134.39 | 72.94 |
| TN | 216 | 0.192 | 55.02 | 3.04 | 31.85 | 106.05 | 120.08 | 73.93 |
| FN | 58 | 0.196 | 53.52 | 2.95 | 33.00 | 107.52 | 119.49 | 74.40 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.7620 | 0.7418 | yes | 0.717 (0.684-0.753) | 0.695 (0.651-0.742) | 0.2153 |
| **logistic_regression** (selected) | 0.7573 | 0.7529 | yes | 0.746 (0.711-0.781) | 0.717 (0.670-0.764) | 0.2046 |
| xgboost | 0.7649 | 0.7401 | yes | 0.722 (0.686-0.757) | 0.697 (0.652-0.743) | 0.2132 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC 0.0244 (0.0067-0.0428), PR-AUC 0.0197 (-0.0076-0.0475). Reported only; it does not change the selected model.

Figures: [module_b__kidney_reduced_roc_pr.html](figures/module_b__kidney_reduced_roc_pr.html), [module_b__kidney_reduced_calibration.html](figures/module_b__kidney_reduced_calibration.html), [module_b__kidney_reduced_decision_curve.html](figures/module_b__kidney_reduced_decision_curve.html), [module_b__kidney_reduced_subgroups.html](figures/module_b__kidney_reduced_subgroups.html)

### `module_b.kidney` - kidney_disease

Selected model: logistic_regression (sigmoid calibration), version `module_b-kidney-logistic_regression-aa3ae4c232`. Role: secondary_kidney. full model with BUN (a kidney-function marker) and uric acid

Validation reproduced from the saved model: ROC-AUC 0.800513 (stored 0.800513).

Test: n = 796, positives = 364 (prevalence 45.7%). ROC-AUC 0.801 (0.769-0.831); PR-AUC 0.795 (0.756-0.832); Brier 0.1794.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.3147 | 0.838 (0.798-0.872) | 0.583 (0.538-0.631) | 0.629 (0.585-0.667) | 0.810 (0.766-0.852) | 0.718 | 0.700 | 60.9% | - | TP 305 / FP 180 / FN 59 / TN 252 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.8005 | 0.8006 | -0.0001 | -0.0546 to 0.0502 |
| pr_auc | 0.7876 | 0.7952 | -0.0076 | -0.0719 to 0.0526 |
| brier | 0.1740 | 0.1794 | -0.0054 | -0.0290 to 0.0202 |
| sensitivity | 0.8011 | 0.8379 | -0.0368 | -0.1078 to 0.0287 |
| specificity | 0.6667 | 0.5833 | 0.0833 | 0.0047 to 0.1582 |
| ppv | 0.6409 | 0.6289 | 0.0120 | -0.0638 to 0.0851 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.457 vs mean predicted 0.451 (in-the-large 0.006, observed/expected 1.01); recalibration intercept 0.04, slope 0.87; largest bin error 0.104 (bins with n >= 50).

Calibration flags: max bin error 0.104 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 71 | 0.065 | 0.169 | 0.104 |
| 0.1-0.2 | 114 | 0.153 | 0.140 | -0.012 |
| 0.2-0.3 | 109 | 0.247 | 0.239 | -0.008 |
| 0.3-0.4 | 96 | 0.346 | 0.385 | 0.040 |
| 0.4-0.5 | 93 | 0.446 | 0.441 | -0.005 |
| 0.5-0.6 | 65 | 0.554 | 0.554 | -0.000 |
| 0.6-0.7 | 61 | 0.644 | 0.623 | -0.021 |
| 0.7-0.8 | 58 | 0.752 | 0.672 | -0.079 |
| 0.8-0.9 | 61 | 0.840 | 0.918 | 0.078 |
| 0.9-1.0 | 68 | 0.959 | 0.926 | -0.033 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 34 of 46 thresholds between 0.05 and 0.50 (from 0.17 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.4260 | 0.4287 | 0 |
| 0.10 | 0.3901 | 0.3970 | 0 |
| 0.15 | 0.3598 | 0.3615 | 0 |
| 0.20 | 0.3357 | 0.3216 | 0 |
| 0.30 | 0.2861 | 0.2247 | 0 |
| 0.40 | 0.2316 | 0.0955 | 0 |
| 0.50 | 0.1897 | -0.0854 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `race=mexican_american`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 350 | 146 | 41.7% | 0.837 | 0.813 | 0.433 | 0.417 | 0.849 | 0.649 |  |
| RIAGENDR | male | 446 | 218 | 48.9% | 0.763 | 0.781 | 0.465 | 0.489 | 0.830 | 0.616 |  |
| age_group | 20-39 | 33 | 8 | 24.2% | 0.445 | 0.275 | 0.137 | 0.242 | 0.125 | 0.333 | < 30 positives |
| age_group | 40-59 | 215 | 67 | 31.2% | 0.759 | 0.640 | 0.291 | 0.312 | 0.657 | 0.543 |  |
| age_group | 60+ | 548 | 289 | 52.7% | 0.803 | 0.832 | 0.533 | 0.527 | 0.900 | 0.648 |  |
| race | mexican_american | 119 | 50 | 42.0% | 0.724 | 0.761 | 0.391 | 0.420 | 0.780 | 0.582 | **flagged** |
| race | nh_asian | 107 | 37 | 34.6% | 0.790 | 0.732 | 0.325 | 0.346 | 0.649 | 0.600 |  |
| race | nh_black | 183 | 94 | 51.4% | 0.821 | 0.838 | 0.497 | 0.514 | 0.872 | 0.689 |  |
| race | nh_white | 271 | 132 | 48.7% | 0.810 | 0.812 | 0.508 | 0.487 | 0.909 | 0.619 |  |
| race | other_hispanic | 71 | 28 | 39.4% | 0.862 | 0.840 | 0.423 | 0.394 | 0.857 | 0.600 | < 30 positives |
| race | other_multi | 45 | 23 | 51.1% | 0.690 | 0.702 | 0.422 | 0.511 | 0.696 | 0.640 | < 30 positives |

**False positives / negatives** at the primary threshold (0.3147): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | sbp_mean | dbp_mean |
|---|---|---|---|---|---|---|---|---|
| TP | 305 | 0.693 | 68.85 | 2.24 | 32.51 | 111.35 | 138.99 | 72.98 |
| FP | 180 | 0.519 | 66.53 | 2.14 | 32.81 | 111.91 | 134.48 | 73.29 |
| TN | 252 | 0.170 | 56.30 | 2.89 | 31.63 | 106.06 | 121.39 | 73.59 |
| FN | 59 | 0.190 | 55.88 | 2.80 | 33.36 | 107.17 | 124.82 | 75.58 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.8210 | 0.7992 | yes | 0.779 (0.747-0.808) | 0.770 (0.730-0.808) | 0.1914 |
| **logistic_regression** (selected) | 0.8176 | 0.8005 | yes | 0.801 (0.769-0.831) | 0.795 (0.756-0.832) | 0.1821 |
| xgboost | 0.8195 | 0.7936 | yes | 0.781 (0.749-0.811) | 0.765 (0.723-0.806) | 0.1908 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`lightgbm`), uncalibrated: ROC-AUC 0.0212 (0.0056-0.0365), PR-AUC 0.0253 (0.0066-0.0433). Reported only; it does not change the selected model.

Figures: [module_b__kidney_roc_pr.html](figures/module_b__kidney_roc_pr.html), [module_b__kidney_calibration.html](figures/module_b__kidney_calibration.html), [module_b__kidney_decision_curve.html](figures/module_b__kidney_decision_curve.html), [module_b__kidney_subgroups.html](figures/module_b__kidney_subgroups.html)

### `module_b.cardiovascular` - cvd_any

Selected model: logistic_regression (sigmoid calibration), version `module_b-cardiovascular-logistic_regression-4846af79f4`. Role: primary.

Validation reproduced from the saved model: ROC-AUC 0.738999 (stored 0.738999).

Test: n = 870, positives = 272 (prevalence 31.3%). ROC-AUC 0.712 (0.677-0.750); PR-AUC 0.506 (0.451-0.571); Brier 0.1914.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.2194 | 0.776 (0.726-0.824) | 0.527 (0.485-0.565) | 0.427 (0.386-0.472) | 0.838 (0.800-0.872) | 0.551 | 0.605 | 56.8% | - | TP 211 / FP 283 / FN 61 / TN 315 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7390 | 0.7124 | 0.0266 | -0.0341 to 0.0890 |
| pr_auc | 0.4865 | 0.5058 | -0.0193 | -0.1106 to 0.0988 |
| brier | 0.1741 | 0.1914 | -0.0173 | -0.0402 to 0.0071 |
| sensitivity | 0.8016 | 0.7757 | 0.0259 | -0.0615 to 0.1082 |
| specificity | 0.5785 | 0.5268 | 0.0517 | -0.0166 to 0.1159 |
| ppv | 0.4244 | 0.4271 | -0.0028 | -0.0728 to 0.0783 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.313 vs mean predicted 0.286 (in-the-large 0.027, observed/expected 1.09); recalibration intercept 0.15, slope 0.87; largest bin error 0.079 (bins with n >= 50).

Calibration flags: max bin error 0.079 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 119 | 0.068 | 0.050 | -0.017 |
| 0.1-0.2 | 223 | 0.152 | 0.184 | 0.032 |
| 0.2-0.3 | 167 | 0.251 | 0.329 | 0.079 |
| 0.3-0.4 | 141 | 0.345 | 0.397 | 0.052 |
| 0.4-0.5 | 104 | 0.451 | 0.442 | -0.008 |
| 0.5-0.6 | 71 | 0.547 | 0.577 | 0.030 |
| 0.6-0.7 | 27 | 0.639 | 0.593 | -0.046 |
| 0.7-0.8 | 17 | 0.735 | 0.588 | -0.147 |
| 0.8-0.9 | 1 | 0.803 | 1.000 | 0.197 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 46 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.2767 | 0.2765 | 0 |
| 0.10 | 0.2438 | 0.2363 | 0 |
| 0.15 | 0.1989 | 0.1913 | 0 |
| 0.20 | 0.1716 | 0.1408 | 0 |
| 0.30 | 0.1013 | 0.0181 | 0 |
| 0.40 | 0.0498 | -0.1456 | 0 |
| 0.50 | 0.0230 | -0.3747 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=60+`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 399 | 99 | 24.8% | 0.744 | 0.443 | 0.266 | 0.248 | 0.788 | 0.379 |  |
| RIAGENDR | male | 471 | 173 | 36.7% | 0.682 | 0.555 | 0.303 | 0.367 | 0.769 | 0.462 |  |
| age_group | 20-39 | 35 | 2 | 5.7% | 0.894 | 0.611 | 0.090 | 0.057 | 0.500 | 0.250 | < 30 positives |
| age_group | 40-59 | 228 | 39 | 17.1% | 0.732 | 0.439 | 0.161 | 0.171 | 0.462 | 0.383 |  |
| age_group | 60+ | 607 | 231 | 38.1% | 0.645 | 0.518 | 0.344 | 0.381 | 0.831 | 0.433 | **flagged** |
| race | mexican_american | 128 | 19 | 14.8% | 0.724 | 0.432 | 0.204 | 0.148 | 0.632 | 0.255 | < 30 positives |
| race | nh_asian | 114 | 25 | 21.9% | 0.669 | 0.391 | 0.174 | 0.219 | 0.360 | 0.273 | < 30 positives |
| race | nh_black | 201 | 59 | 29.4% | 0.671 | 0.411 | 0.268 | 0.294 | 0.712 | 0.400 |  |
| race | nh_white | 303 | 131 | 43.2% | 0.666 | 0.585 | 0.379 | 0.432 | 0.924 | 0.506 |  |
| race | other_hispanic | 75 | 20 | 26.7% | 0.642 | 0.441 | 0.266 | 0.267 | 0.650 | 0.317 | < 30 positives |
| race | other_multi | 49 | 18 | 36.7% | 0.701 | 0.548 | 0.283 | 0.367 | 0.778 | 0.483 | < 30 positives |

**False positives / negatives** at the primary threshold (0.2194): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | sbp_mean | dbp_mean |
|---|---|---|---|---|---|---|---|---|
| TP | 211 | 0.434 | 70.33 | 2.25 | 33.33 | 114.24 | 132.28 | 69.59 |
| FP | 283 | 0.381 | 69.34 | 2.05 | 32.87 | 110.57 | 131.85 | 70.35 |
| TN | 315 | 0.125 | 54.75 | 2.85 | 31.68 | 106.13 | 128.83 | 77.34 |
| FN | 61 | 0.156 | 61.18 | 3.00 | 30.50 | 107.41 | 138.46 | 79.26 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.7282 | 0.7127 | yes | 0.675 (0.638-0.713) | 0.460 (0.410-0.523) | 0.2047 |
| **logistic_regression** (selected) | 0.7336 | 0.7390 | yes | 0.712 (0.677-0.750) | 0.506 (0.451-0.571) | 0.2157 |
| xgboost | 0.7365 | 0.7376 | yes | 0.703 (0.668-0.739) | 0.495 (0.444-0.561) | 0.2163 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC 0.0094 (-0.0042-0.0242), PR-AUC 0.0107 (-0.0163-0.0420). Reported only; it does not change the selected model.

Figures: [module_b__cardiovascular_roc_pr.html](figures/module_b__cardiovascular_roc_pr.html), [module_b__cardiovascular_calibration.html](figures/module_b__cardiovascular_calibration.html), [module_b__cardiovascular_decision_curve.html](figures/module_b__cardiovascular_decision_curve.html), [module_b__cardiovascular_subgroups.html](figures/module_b__cardiovascular_subgroups.html)

### `module_b.eye` - retinopathy

Selected model: logistic_regression (sigmoid calibration), version `module_b-eye-logistic_regression-81e7af96f4`. Role: primary. weak signal on validation (ROC-AUC 0.637); described as such

Validation reproduced from the saved model: ROC-AUC 0.637146 (stored 0.637146).

Test: n = 867, positives = 175 (prevalence 20.2%). ROC-AUC 0.666 (0.617-0.710); PR-AUC 0.357 (0.292-0.427); Brier 0.1511.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.1445 | 0.823 (0.760-0.876) | 0.324 (0.289-0.359) | 0.235 (0.201-0.270) | 0.878 (0.838-0.918) | 0.366 | 0.424 | 70.6% | - | TP 144 / FP 468 / FN 31 / TN 224 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.6371 | 0.6657 | -0.0286 | -0.1122 to 0.0524 |
| pr_auc | 0.3102 | 0.3565 | -0.0463 | -0.1477 to 0.0614 |
| brier | 0.1658 | 0.1511 | 0.0147 | -0.0107 to 0.0409 |
| sensitivity | 0.8061 | 0.8229 | -0.0167 | -0.1207 to 0.0778 |
| specificity | 0.3295 | 0.3237 | 0.0058 | -0.0529 to 0.0665 |
| ppv | 0.2508 | 0.2353 | 0.0155 | -0.0436 to 0.0730 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.202 vs mean predicted 0.220 (in-the-large -0.019, observed/expected 0.92); recalibration intercept -0.12, slope 0.93; largest bin error 0.035 (bins with n >= 50).

Calibration flags: none.

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 57 | 0.088 | 0.123 | 0.035 |
| 0.1-0.2 | 417 | 0.148 | 0.125 | -0.023 |
| 0.2-0.3 | 211 | 0.241 | 0.223 | -0.019 |
| 0.3-0.4 | 109 | 0.348 | 0.367 | 0.019 |
| 0.4-0.5 | 46 | 0.442 | 0.348 | -0.094 |
| 0.5-0.6 | 20 | 0.537 | 0.400 | -0.137 |
| 0.6-0.7 | 6 | 0.631 | 0.667 | 0.036 |
| 0.7-0.8 | 1 | 0.746 | 1.000 | 0.254 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 34 of 46 thresholds between 0.05 and 0.50 (from 0.13 to 0.49).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.1598 | 0.1598 | 0 |
| 0.10 | 0.1115 | 0.1132 | 0 |
| 0.15 | 0.0759 | 0.0610 | 0 |
| 0.20 | 0.0539 | 0.0023 | 0 |
| 0.30 | 0.0237 | -0.1402 | 0 |
| 0.40 | -0.0004 | -0.3303 | 0 |
| 0.50 | -0.0012 | -0.5963 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `race=nh_black`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 394 | 84 | 21.3% | 0.685 | 0.383 | 0.198 | 0.213 | 0.762 | 0.283 |  |
| RIAGENDR | male | 473 | 91 | 19.2% | 0.659 | 0.357 | 0.239 | 0.192 | 0.879 | 0.207 |  |
| age_group | 20-39 | 36 | 6 | 16.7% | 0.661 | 0.475 | 0.199 | 0.167 | 0.667 | 0.182 | < 30 positives |
| age_group | 40-59 | 227 | 40 | 17.6% | 0.710 | 0.335 | 0.202 | 0.176 | 0.825 | 0.221 |  |
| age_group | 60+ | 604 | 129 | 21.4% | 0.649 | 0.362 | 0.229 | 0.214 | 0.829 | 0.243 |  |
| race | mexican_american | 126 | 24 | 19.0% | 0.787 | 0.483 | 0.211 | 0.190 | 0.958 | 0.256 | < 30 positives |
| race | nh_asian | 112 | 27 | 24.1% | 0.627 | 0.488 | 0.241 | 0.241 | 0.815 | 0.234 | < 30 positives |
| race | nh_black | 201 | 46 | 22.9% | 0.601 | 0.316 | 0.198 | 0.229 | 0.630 | 0.254 | **flagged** |
| race | nh_white | 304 | 57 | 18.8% | 0.697 | 0.348 | 0.216 | 0.188 | 0.877 | 0.242 |  |
| race | other_hispanic | 75 | 13 | 17.3% | 0.643 | 0.371 | 0.273 | 0.173 | 0.923 | 0.190 | < 30 positives |
| race | other_multi | 49 | 8 | 16.3% | 0.787 | 0.516 | 0.238 | 0.163 | 1.000 | 0.182 | < 30 positives |

**False positives / negatives** at the primary threshold (0.1445): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | sbp_mean | dbp_mean |
|---|---|---|---|---|---|---|---|---|
| TP | 144 | 0.313 | 65.17 | 2.23 | 32.42 | 108.75 | 137.93 | 72.82 |
| FP | 468 | 0.249 | 64.09 | 2.37 | 32.84 | 110.66 | 128.82 | 71.89 |
| TN | 224 | 0.116 | 61.88 | 2.70 | 31.96 | 108.52 | 131.26 | 76.60 |
| FN | 31 | 0.114 | 64.19 | 2.87 | 29.68 | 103.43 | 137.07 | 77.40 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.6621 | 0.6345 | yes | 0.702 (0.659-0.744) | 0.359 (0.301-0.430) | 0.1607 |
| **logistic_regression** (selected) | 0.6800 | 0.6371 | yes | 0.666 (0.617-0.710) | 0.357 (0.292-0.427) | 0.2270 |
| xgboost | 0.6772 | 0.6526 | yes | 0.690 (0.645-0.734) | 0.336 (0.284-0.409) | 0.2141 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC -0.0240 (-0.0463--0.0027), PR-AUC 0.0201 (-0.0144-0.0508). Reported only; it does not change the selected model.

Figures: [module_b__eye_roc_pr.html](figures/module_b__eye_roc_pr.html), [module_b__eye_calibration.html](figures/module_b__eye_calibration.html), [module_b__eye_decision_curve.html](figures/module_b__eye_decision_curve.html), [module_b__eye_subgroups.html](figures/module_b__eye_subgroups.html)

### `module_b.neuropathy` - peripheral_neuropathy

Selected model: logistic_regression (sigmoid calibration), version `module_b-neuropathy-logistic_regression-6d1f81cbde`. Role: primary. 1999-2004 data, stratified test split, not a later cycle

Validation reproduced from the saved model: ROC-AUC 0.759429 (stored 0.759429).

Test: n = 219, positives = 69 (prevalence 31.5%). ROC-AUC 0.664 (0.584-0.743); PR-AUC 0.503 (0.398-0.631); Brier 0.1994.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.2905 | 0.681 (0.571-0.797) | 0.547 (0.470-0.627) | 0.409 (0.325-0.500) | 0.788 (0.713-0.865) | 0.511 | 0.589 | 52.5% | - | TP 47 / FP 68 / FN 22 / TN 82 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7594 | 0.6638 | 0.0957 | -0.0063 to 0.2037 |
| pr_auc | 0.5347 | 0.5028 | 0.0318 | -0.1302 to 0.2156 |
| brier | 0.1851 | 0.1994 | -0.0143 | -0.0483 to 0.0201 |
| sensitivity | 0.8000 | 0.6812 | 0.1188 | -0.0326 to 0.2675 |
| specificity | 0.6198 | 0.5467 | 0.0732 | -0.0445 to 0.1824 |
| ppv | 0.4889 | 0.4087 | 0.0802 | -0.0499 to 0.2176 |

**Flag:** ROC-AUC drop 0.096 > 0.05.

**Calibration (test):** observed 0.315 vs mean predicted 0.313 (in-the-large 0.003, observed/expected 1.01); recalibration intercept 0.01, slope 1.09; largest bin error 0.010 (bins with n >= 50).

Calibration flags: none.

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 3 | 0.089 | 0.333 | 0.245 |
| 0.1-0.2 | 31 | 0.162 | 0.161 | -0.001 |
| 0.2-0.3 | 81 | 0.256 | 0.247 | -0.010 |
| 0.3-0.4 | 57 | 0.343 | 0.351 | 0.008 |
| 0.4-0.5 | 28 | 0.444 | 0.393 | -0.051 |
| 0.5-0.6 | 18 | 0.542 | 0.667 | 0.125 |
| 0.6-0.7 | 1 | 0.658 | 0.000 | -0.658 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 38 of 46 thresholds between 0.05 and 0.50 (from 0.06 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.2790 | 0.2790 | 0 |
| 0.10 | 0.2354 | 0.2390 | 0 |
| 0.15 | 0.1977 | 0.1942 | 0 |
| 0.20 | 0.1484 | 0.1438 | 0 |
| 0.30 | 0.0770 | 0.0215 | 0 |
| 0.40 | 0.0320 | -0.1416 | 0 |
| 0.50 | 0.0228 | -0.3699 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: none.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 111 | 29 | 26.1% | 0.636 | 0.474 | 0.274 | 0.261 | 0.552 | 0.381 | < 30 positives |
| RIAGENDR | male | 108 | 40 | 37.0% | 0.649 | 0.524 | 0.352 | 0.370 | 0.775 | 0.425 |  |
| age_group | 40-59 | 65 | 16 | 24.6% | 0.742 | 0.543 | 0.240 | 0.246 | 0.438 | 0.467 | < 30 positives |
| age_group | 60+ | 154 | 53 | 34.4% | 0.629 | 0.511 | 0.343 | 0.344 | 0.755 | 0.400 |  |
| race | mexican_american | 61 | 20 | 32.8% | 0.535 | 0.466 | 0.309 | 0.328 | 0.550 | 0.324 | < 30 positives |
| race | nh_black | 55 | 17 | 30.9% | 0.845 | 0.721 | 0.312 | 0.309 | 0.882 | 0.577 | < 30 positives |
| race | nh_white | 82 | 27 | 32.9% | 0.642 | 0.456 | 0.333 | 0.329 | 0.704 | 0.396 | < 30 positives |
| race | other_hispanic | 13 | 3 | 23.1% | 0.400 | 0.255 | 0.176 | 0.231 | 0.000 | 0.000 | < 30 positives |
| race | other_multi | 8 | 2 | 25.0% | 0.917 | 0.833 | 0.361 | 0.250 | 1.000 | 0.333 | < 30 positives |

**False positives / negatives** at the primary threshold (0.2905): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | sbp_mean | dbp_mean |
|---|---|---|---|---|---|---|---|---|
| TP | 47 | 0.422 | 69.53 | 1.81 | 30.98 | 108.19 | 136.73 | 65.67 |
| FP | 68 | 0.379 | 67.25 | 1.97 | 32.06 | 111.18 | 133.15 | 68.11 |
| TN | 82 | 0.218 | 59.12 | 2.26 | 31.68 | 104.53 | 136.47 | 70.94 |
| FN | 22 | 0.226 | 61.73 | 3.16 | 29.21 | 102.44 | 143.21 | 69.10 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| lightgbm | 0.6362 | 0.7410 | yes | 0.623 (0.538-0.712) | 0.434 (0.335-0.561) | 0.2122 |
| **logistic_regression** (selected) | 0.6683 | 0.7594 | yes | 0.664 (0.584-0.743) | 0.503 (0.398-0.631) | 0.2283 |
| xgboost | 0.6516 | 0.7455 | yes | 0.649 (0.571-0.734) | 0.462 (0.363-0.598) | 0.2283 |

Paired test difference, selected (`logistic_regression`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC 0.0144 (-0.0335-0.0645), PR-AUC 0.0405 (-0.0237-0.1073). Reported only; it does not change the selected model.

Figures: [module_b__neuropathy_roc_pr.html](figures/module_b__neuropathy_roc_pr.html), [module_b__neuropathy_calibration.html](figures/module_b__neuropathy_calibration.html), [module_b__neuropathy_decision_curve.html](figures/module_b__neuropathy_decision_curve.html), [module_b__neuropathy_subgroups.html](figures/module_b__neuropathy_subgroups.html)

### `module_b.kidney_reduced_no_bp` - kidney_disease

Selected model: logistic_regression (sigmoid calibration), version `module_b-kidney_reduced_no_bp-logistic_regression-a7d9fd07ba`. Role: no_bp_variant.

Validation reproduced from the saved model: ROC-AUC 0.732691 (stored 0.732691).

Test: n = 796, positives = 364 (prevalence 45.7%). ROC-AUC 0.737 (0.702-0.771); PR-AUC 0.707 (0.659-0.756); Brier 0.2078.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.3107 | 0.849 (0.809-0.883) | 0.433 (0.387-0.482) | 0.558 (0.515-0.593) | 0.773 (0.719-0.825) | 0.673 | 0.623 | 69.6% | - | TP 309 / FP 245 / FN 55 / TN 187 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7327 | 0.7369 | -0.0042 | -0.0650 to 0.0556 |
| pr_auc | 0.7000 | 0.7069 | -0.0068 | -0.0960 to 0.0753 |
| brier | 0.2033 | 0.2078 | -0.0045 | -0.0279 to 0.0176 |
| sensitivity | 0.8011 | 0.8489 | -0.0478 | -0.1192 to 0.0176 |
| specificity | 0.4726 | 0.4329 | 0.0397 | -0.0412 to 0.1225 |
| ppv | 0.5301 | 0.5578 | -0.0277 | -0.0986 to 0.0421 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.457 vs mean predicted 0.433 (in-the-large 0.024, observed/expected 1.06); recalibration intercept 0.12, slope 0.86; largest bin error 0.101 (bins with n >= 50).

Calibration flags: max bin error 0.101 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 39 | 0.070 | 0.231 | 0.161 |
| 0.1-0.2 | 83 | 0.154 | 0.229 | 0.075 |
| 0.2-0.3 | 111 | 0.252 | 0.225 | -0.027 |
| 0.3-0.4 | 142 | 0.349 | 0.338 | -0.011 |
| 0.4-0.5 | 127 | 0.453 | 0.441 | -0.012 |
| 0.5-0.6 | 110 | 0.545 | 0.645 | 0.101 |
| 0.6-0.7 | 86 | 0.644 | 0.651 | 0.007 |
| 0.7-0.8 | 58 | 0.748 | 0.759 | 0.010 |
| 0.8-0.9 | 23 | 0.835 | 0.913 | 0.078 |
| 0.9-1.0 | 17 | 0.965 | 0.882 | -0.082 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 30 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.4291 | 0.4287 | 0 |
| 0.10 | 0.3899 | 0.3970 | 0 |
| 0.15 | 0.3520 | 0.3615 | 0 |
| 0.20 | 0.3160 | 0.3216 | 0 |
| 0.30 | 0.2550 | 0.2247 | 0 |
| 0.40 | 0.1981 | 0.0955 | 0 |
| 0.50 | 0.1508 | -0.0854 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=40-59`, `race=mexican_american`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 350 | 146 | 41.7% | 0.777 | 0.711 | 0.419 | 0.417 | 0.870 | 0.540 |  |
| RIAGENDR | male | 446 | 218 | 48.9% | 0.700 | 0.706 | 0.445 | 0.489 | 0.835 | 0.571 |  |
| age_group | 20-39 | 33 | 8 | 24.2% | 0.395 | 0.252 | 0.138 | 0.242 | 0.125 | 0.500 | < 30 positives |
| age_group | 40-59 | 215 | 67 | 31.2% | 0.663 | 0.481 | 0.289 | 0.312 | 0.582 | 0.459 | **flagged** |
| age_group | 60+ | 548 | 289 | 52.7% | 0.737 | 0.752 | 0.508 | 0.527 | 0.931 | 0.576 |  |
| race | mexican_american | 119 | 50 | 42.0% | 0.642 | 0.682 | 0.349 | 0.420 | 0.600 | 0.462 | **flagged** |
| race | nh_asian | 107 | 37 | 34.6% | 0.765 | 0.665 | 0.285 | 0.346 | 0.649 | 0.558 |  |
| race | nh_black | 183 | 94 | 51.4% | 0.783 | 0.792 | 0.501 | 0.514 | 0.957 | 0.600 |  |
| race | nh_white | 271 | 132 | 48.7% | 0.734 | 0.699 | 0.493 | 0.487 | 0.932 | 0.569 |  |
| race | other_hispanic | 71 | 28 | 39.4% | 0.729 | 0.709 | 0.405 | 0.394 | 0.857 | 0.500 | < 30 positives |
| race | other_multi | 45 | 23 | 51.1% | 0.599 | 0.606 | 0.420 | 0.511 | 0.783 | 0.562 | < 30 positives |

**False positives / negatives** at the primary threshold (0.3107): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | told_high_bp | on_bp_meds |
|---|---|---|---|---|---|---|---|---|
| TP | 309 | 0.588 | 69.24 | 2.24 | 32.55 | 111.53 | 0.85 | 0.78 |
| FP | 245 | 0.478 | 66.49 | 2.14 | 32.12 | 110.47 | 0.80 | 0.70 |
| TN | 187 | 0.191 | 52.79 | 3.15 | 32.11 | 105.83 | 0.42 | 0.37 |
| FN | 55 | 0.192 | 52.73 | 2.85 | 33.20 | 105.97 | 0.35 | 0.33 |

Figures: [module_b__kidney_reduced_no_bp_roc_pr.html](figures/module_b__kidney_reduced_no_bp_roc_pr.html), [module_b__kidney_reduced_no_bp_calibration.html](figures/module_b__kidney_reduced_no_bp_calibration.html), [module_b__kidney_reduced_no_bp_decision_curve.html](figures/module_b__kidney_reduced_no_bp_decision_curve.html), [module_b__kidney_reduced_no_bp_subgroups.html](figures/module_b__kidney_reduced_no_bp_subgroups.html)

### `module_b.cardiovascular_no_bp` - cvd_any

Selected model: logistic_regression (sigmoid calibration), version `module_b-cardiovascular_no_bp-logistic_regression-64fb532e0e`. Role: no_bp_variant.

Validation reproduced from the saved model: ROC-AUC 0.739243 (stored 0.739243).

Test: n = 870, positives = 272 (prevalence 31.3%). ROC-AUC 0.723 (0.688-0.759); PR-AUC 0.506 (0.454-0.575); Brier 0.1887.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.2411 | 0.772 (0.723-0.822) | 0.560 (0.520-0.602) | 0.444 (0.401-0.488) | 0.844 (0.808-0.878) | 0.564 | 0.626 | 54.4% | - | TP 210 / FP 263 / FN 62 / TN 335 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.7392 | 0.7228 | 0.0165 | -0.0427 to 0.0773 |
| pr_auc | 0.5084 | 0.5064 | 0.0019 | -0.1001 to 0.1201 |
| brier | 0.1725 | 0.1887 | -0.0162 | -0.0388 to 0.0072 |
| sensitivity | 0.8016 | 0.7721 | 0.0295 | -0.0629 to 0.1151 |
| specificity | 0.5785 | 0.5602 | 0.0183 | -0.0453 to 0.0811 |
| ppv | 0.4244 | 0.4440 | -0.0196 | -0.0931 to 0.0579 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.313 vs mean predicted 0.295 (in-the-large 0.018, observed/expected 1.06); recalibration intercept 0.10, slope 0.90; largest bin error 0.074 (bins with n >= 50).

Calibration flags: max bin error 0.074 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 122 | 0.065 | 0.066 | 0.001 |
| 0.1-0.2 | 194 | 0.154 | 0.160 | 0.006 |
| 0.2-0.3 | 176 | 0.248 | 0.312 | 0.065 |
| 0.3-0.4 | 138 | 0.346 | 0.420 | 0.074 |
| 0.4-0.5 | 112 | 0.448 | 0.411 | -0.038 |
| 0.5-0.6 | 75 | 0.548 | 0.533 | -0.015 |
| 0.6-0.7 | 37 | 0.647 | 0.676 | 0.028 |
| 0.7-0.8 | 16 | 0.737 | 0.562 | -0.175 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 46 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.50).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.2774 | 0.2765 | 0 |
| 0.10 | 0.2416 | 0.2363 | 0 |
| 0.15 | 0.2046 | 0.1913 | 0 |
| 0.20 | 0.1756 | 0.1408 | 0 |
| 0.30 | 0.1061 | 0.0181 | 0 |
| 0.40 | 0.0460 | -0.1456 | 0 |
| 0.50 | 0.0230 | -0.3747 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_group=60+`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RIAGENDR | female | 399 | 99 | 24.8% | 0.754 | 0.450 | 0.277 | 0.248 | 0.788 | 0.400 |  |
| RIAGENDR | male | 471 | 173 | 36.7% | 0.693 | 0.556 | 0.310 | 0.367 | 0.763 | 0.475 |  |
| age_group | 20-39 | 35 | 2 | 5.7% | 0.803 | 0.567 | 0.086 | 0.057 | 0.500 | 0.500 | < 30 positives |
| age_group | 40-59 | 228 | 39 | 17.1% | 0.746 | 0.436 | 0.166 | 0.171 | 0.436 | 0.415 |  |
| age_group | 60+ | 607 | 231 | 38.1% | 0.658 | 0.520 | 0.355 | 0.381 | 0.831 | 0.447 | **flagged** |
| race | mexican_american | 128 | 19 | 14.8% | 0.763 | 0.526 | 0.209 | 0.148 | 0.684 | 0.289 | < 30 positives |
| race | nh_asian | 114 | 25 | 21.9% | 0.690 | 0.377 | 0.175 | 0.219 | 0.360 | 0.321 | < 30 positives |
| race | nh_black | 201 | 59 | 29.4% | 0.682 | 0.411 | 0.285 | 0.294 | 0.746 | 0.407 |  |
| race | nh_white | 303 | 131 | 43.2% | 0.677 | 0.576 | 0.390 | 0.432 | 0.916 | 0.511 |  |
| race | other_hispanic | 75 | 20 | 26.7% | 0.655 | 0.472 | 0.264 | 0.267 | 0.500 | 0.345 | < 30 positives |
| race | other_multi | 49 | 18 | 36.7% | 0.690 | 0.510 | 0.297 | 0.367 | 0.778 | 0.500 | < 30 positives |

**False positives / negatives** at the primary threshold (0.2411): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | RIDAGEYR | INDFMPIR | BMXBMI | BMXWAIST | told_high_bp | on_bp_meds |
|---|---|---|---|---|---|---|---|---|
| TP | 210 | 0.451 | 70.61 | 2.24 | 33.23 | 114.15 | 0.89 | 0.82 |
| FP | 263 | 0.403 | 70.19 | 2.07 | 32.80 | 110.97 | 0.82 | 0.77 |
| TN | 335 | 0.135 | 54.95 | 2.78 | 31.79 | 106.05 | 0.48 | 0.39 |
| FN | 62 | 0.169 | 60.37 | 3.02 | 30.80 | 107.42 | 0.74 | 0.64 |

Figures: [module_b__cardiovascular_no_bp_roc_pr.html](figures/module_b__cardiovascular_no_bp_roc_pr.html), [module_b__cardiovascular_no_bp_calibration.html](figures/module_b__cardiovascular_no_bp_calibration.html), [module_b__cardiovascular_no_bp_decision_curve.html](figures/module_b__cardiovascular_no_bp_decision_curve.html), [module_b__cardiovascular_no_bp_subgroups.html](figures/module_b__cardiovascular_no_bp_subgroups.html)

### Module B extras

**BP-method shift.** 2011-2016 BP was auscultatory, the 2017-2018 test cycle is oscillometric.

| Dataset | Split | BP method | n |
|---|---|---|---|
| kidney | train | Missing | 51 |
| kidney | train | auscultatory | 1,597 |
| kidney | test | Missing | 100 |
| kidney | test | oscillometric | 696 |
| cardiovascular | train | Missing | 117 |
| cardiovascular | train | auscultatory | 1,684 |
| cardiovascular | test | Missing | 150 |
| cardiovascular | test | oscillometric | 720 |
| eye | train | Missing | 113 |
| eye | train | auscultatory | 1,684 |
| eye | test | Missing | 148 |
| eye | test | oscillometric | 719 |

| Dataset | Variable | Split | n | Mean | SD | Q1 | Median | Q3 |
|---|---|---|---|---|---|---|---|---|
| kidney | sbp_mean | train | 1,597 | 132.10 | 19.61 | 118.0 | 129.3 | 142.0 |
| kidney | sbp_mean | test | 696 | 131.07 | 20.85 | 115.9 | 128.7 | 143.0 |
| kidney | dbp_mean | train | 1,588 | 68.99 | 12.64 | 60.7 | 69.3 | 76.7 |
| kidney | dbp_mean | test | 696 | 73.45 | 11.38 | 65.7 | 73.0 | 80.8 |
| kidney | hypertension | train | 1,634 | 0.82 | 0.39 | 1.0 | 1.0 | 1.0 |
| kidney | hypertension | test | 771 | 0.85 | 0.36 | 1.0 | 1.0 | 1.0 |
| cardiovascular | sbp_mean | train | 1,684 | 131.75 | 19.40 | 118.0 | 129.3 | 142.0 |
| cardiovascular | sbp_mean | test | 720 | 131.29 | 20.88 | 116.0 | 129.2 | 143.0 |
| cardiovascular | dbp_mean | train | 1,677 | 68.76 | 12.64 | 60.7 | 69.3 | 76.7 |
| cardiovascular | dbp_mean | test | 720 | 73.59 | 11.31 | 66.0 | 73.3 | 81.0 |
| cardiovascular | hypertension | train | 1,766 | 0.82 | 0.38 | 1.0 | 1.0 | 1.0 |
| cardiovascular | hypertension | test | 830 | 0.85 | 0.35 | 1.0 | 1.0 | 1.0 |
| eye | sbp_mean | train | 1,684 | 131.47 | 19.51 | 117.3 | 128.7 | 142.0 |
| eye | sbp_mean | test | 719 | 131.28 | 20.86 | 116.0 | 129.3 | 143.0 |
| eye | dbp_mean | train | 1,673 | 68.71 | 12.73 | 60.7 | 69.3 | 76.7 |
| eye | dbp_mean | test | 719 | 73.59 | 11.32 | 65.7 | 73.3 | 81.0 |
| eye | hypertension | train | 1,766 | 0.83 | 0.38 | 1.0 | 1.0 | 1.0 |
| eye | hypertension | test | 827 | 0.85 | 0.36 | 1.0 | 1.0 | 1.0 |

**No-BP variants (pre-registered; trained on TRAIN, thresholds on VALIDATION).** Paired difference = selected parent minus variant, calibrated probabilities. Reported only; never used to switch models.

| Variant | Parent | Parent test ROC-AUC | Variant test ROC-AUC | Paired difference | Parent slope | Variant slope |
|---|---|---|---|---|---|---|
| `kidney_reduced_no_bp` | `kidney_reduced` | 0.746 (0.711-0.781) | 0.737 (0.702-0.771) | 0.0091 (-0.0064-0.0261) | 0.90 | 0.86 |
| `cardiovascular_no_bp` | `cardiovascular` | 0.712 (0.677-0.750) | 0.723 (0.688-0.759) | -0.0104 (-0.0217-0.0013) | 0.87 | 0.90 |

**Exploratory CV-mortality Cox model - EXPLORATORY - not used for any claim.** Test n = 830, cardiovascular deaths = 12, follow-up median 24 months (Q1 17, Q3 30). C-index 0.853 (0.751-0.934) (validation 0.791 (0.714-0.867)). 60-month calibration: not evaluated: the 2017-2018 cycle's follow-up (to 2019-12-31) is shorter than the 60-month horizon

**What this does and does not show.** It shows how strongly each complication indicator is associated with a diagnosed patient's profile in a later NHANES cycle (2017-2018; neuropathy: a held-out split of 1999-2004, so not a later period). The labels are cross-sectional (present at the survey visit), so these are associations, not predictions of future complications. The kidney result that supports a claim is the reduced model without BUN and uric acid; the full model partly measures kidney function directly. The eye model was a weak signal on validation. The test cycle measured BP with a different method, which is why the no-BP variants are shown. The survival model is exploratory and is not used for any claim.

## Module C - 30-day readmission (patient-grouped UCI test split)

### `module_c.readmit_30d` - readmit_30d

Selected model: random_forest (sigmoid calibration), version `module_c-readmit_30d-c48b492a58`. Role: primary.

Validation reproduced from the saved model: ROC-AUC 0.670525 (stored 0.670525).

Test: n = 14,913, positives = 1,658 (prevalence 11.1%), patients = 10,499. ROC-AUC 0.669 (0.653-0.686); PR-AUC 0.218 (0.193-0.246); Brier 0.0945.

| Operating point | Threshold (from validation) | Sensitivity | Specificity | PPV | NPV | F1 | Accuracy | Flagged | Lift | Confusion matrix |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 0.0806 | 0.814 (0.794-0.833) | 0.392 (0.383-0.401) | 0.143 (0.135-0.152) | 0.944 (0.938-0.950) | 0.244 | 0.439 | 63.1% | 1.29 | TP 1,349 / FP 8,062 / FN 309 / TN 5,193 |
| capacity | 0.1604 | 0.367 (0.336-0.401) | 0.827 (0.819-0.836) | 0.210 (0.192-0.230) | 0.913 (0.908-0.918) | 0.267 | 0.776 | 19.5% | 1.89 | TP 609 / FP 2,292 / FN 1,049 / TN 10,963 |

**Validation vs test** (threshold metrics at the primary threshold; drop = validation minus test; for Brier a negative drop means test is worse):

| Metric | Validation | Test | Drop | 95% CI of drop |
|---|---|---|---|---|
| roc_auc | 0.6705 | 0.6690 | 0.0015 | -0.0216 to 0.0220 |
| pr_auc | 0.2284 | 0.2183 | 0.0101 | -0.0255 to 0.0472 |
| brier | 0.0983 | 0.0945 | 0.0038 | -0.0021 to 0.0101 |
| sensitivity | 0.8000 | 0.8136 | -0.0136 | -0.0451 to 0.0138 |
| specificity | 0.3919 | 0.3918 | 0.0001 | -0.0132 to 0.0128 |
| ppv | 0.1481 | 0.1433 | 0.0047 | -0.0074 to 0.0161 |

ROC-AUC drop is not above the 0.05 flag limit.

**Calibration (test):** observed 0.111 vs mean predicted 0.115 (in-the-large -0.003, observed/expected 0.97); recalibration intercept -0.04, slope 1.00; largest bin error 0.075 (bins with n >= 50).

Calibration flags: max bin error 0.075 > 0.05 (bins with n >= 50).

| Predicted bin | n | Mean predicted | Observed | Observed - predicted |
|---|---|---|---|---|
| 0.0-0.1 | 7,594 | 0.066 | 0.066 | -0.000 |
| 0.1-0.2 | 5,608 | 0.137 | 0.132 | -0.005 |
| 0.2-0.3 | 1,413 | 0.234 | 0.206 | -0.028 |
| 0.3-0.4 | 230 | 0.336 | 0.391 | 0.055 |
| 0.4-0.5 | 68 | 0.425 | 0.500 | 0.075 |

**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). The model's net benefit is above both treat-all and treat-none at 40 of 46 thresholds between 0.05 and 0.50 (from 0.05 to 0.44).

| Threshold | Model | Treat all | Treat none |
|---|---|---|---|
| 0.05 | 0.0662 | 0.0644 | 0 |
| 0.10 | 0.0316 | 0.0124 | 0 |
| 0.15 | 0.0138 | -0.0457 | 0 |
| 0.20 | 0.0061 | -0.1110 | 0 |
| 0.30 | 0.0033 | -0.2697 | 0 |
| 0.40 | 0.0008 | -0.4814 | 0 |
| 0.50 | 0.0000 | -0.7776 | 0 |

**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test ROC-AUC and the group has >= 30 positives. Flagged: `age_band=[90-100)`.

| Variable | Group | n | Positives | Prevalence | ROC-AUC | PR-AUC | Mean predicted | Observed | Sensitivity | PPV | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| age_band | [0-10) | 26 | 1 | 3.8% | 0.320 | 0.056 | 0.036 | 0.038 | 0.000 | n/a | < 30 positives |
| age_band | [10-20) | 86 | 3 | 3.5% | 0.944 | 0.306 | 0.070 | 0.035 | 1.000 | 0.125 | < 30 positives |
| age_band | [20-30) | 300 | 45 | 15.0% | 0.809 | 0.396 | 0.147 | 0.150 | 0.889 | 0.258 |  |
| age_band | [30-40) | 526 | 55 | 10.5% | 0.781 | 0.364 | 0.109 | 0.105 | 0.764 | 0.176 |  |
| age_band | [40-50) | 1,425 | 142 | 10.0% | 0.646 | 0.201 | 0.098 | 0.100 | 0.606 | 0.139 |  |
| age_band | [50-60) | 2,644 | 272 | 10.3% | 0.708 | 0.250 | 0.103 | 0.103 | 0.743 | 0.160 |  |
| age_band | [60-70) | 3,188 | 350 | 11.0% | 0.662 | 0.196 | 0.111 | 0.110 | 0.794 | 0.145 |  |
| age_band | [70-80) | 3,823 | 428 | 11.2% | 0.641 | 0.200 | 0.122 | 0.112 | 0.846 | 0.129 |  |
| age_band | [80-90) | 2,495 | 313 | 12.5% | 0.633 | 0.201 | 0.128 | 0.125 | 0.933 | 0.141 |  |
| age_band | [90-100) | 400 | 49 | 12.2% | 0.578 | 0.193 | 0.125 | 0.122 | 0.898 | 0.135 | **flagged** |
| gender | Female | 8,079 | 889 | 11.0% | 0.689 | 0.233 | 0.118 | 0.110 | 0.843 | 0.142 |  |
| gender | Male | 6,834 | 769 | 11.3% | 0.647 | 0.201 | 0.111 | 0.113 | 0.780 | 0.145 |  |
| race | AfricanAmerican | 2,775 | 295 | 10.6% | 0.680 | 0.202 | 0.115 | 0.106 | 0.807 | 0.142 |  |
| race | Asian | 101 | 9 | 8.9% | 0.801 | 0.294 | 0.103 | 0.089 | 0.889 | 0.140 | < 30 positives |
| race | Caucasian | 11,160 | 1,267 | 11.4% | 0.663 | 0.223 | 0.116 | 0.114 | 0.818 | 0.144 |  |
| race | Hispanic | 305 | 31 | 10.2% | 0.727 | 0.230 | 0.101 | 0.102 | 0.774 | 0.156 |  |
| race | Missing | 339 | 34 | 10.0% | 0.646 | 0.181 | 0.095 | 0.100 | 0.706 | 0.140 |  |
| race | Other | 233 | 22 | 9.4% | 0.719 | 0.403 | 0.101 | 0.094 | 0.818 | 0.137 | < 30 positives |
| admission_type | Elective | 2,871 | 281 | 9.8% | 0.679 | 0.218 | 0.105 | 0.098 | 0.747 | 0.136 |  |
| admission_type | Emergency | 7,872 | 924 | 11.7% | 0.665 | 0.217 | 0.119 | 0.117 | 0.852 | 0.147 |  |
| admission_type | NULL | 775 | 80 | 10.3% | 0.663 | 0.190 | 0.108 | 0.103 | 0.738 | 0.135 |  |
| admission_type | Newborn | 1 | 0 | 0.0% | n/a | n/a | 0.099 | 0.000 | n/a | 0.000 | < 30 positives |
| admission_type | Not Available | 650 | 69 | 10.6% | 0.649 | 0.178 | 0.115 | 0.106 | 0.841 | 0.125 |  |
| admission_type | Not Mapped | 53 | 6 | 11.3% | 0.486 | 0.201 | 0.077 | 0.113 | 0.333 | 0.167 | < 30 positives |
| admission_type | Trauma Center | 2 | 0 | 0.0% | n/a | n/a | 0.068 | 0.000 | n/a | n/a | < 30 positives |
| admission_type | Urgent | 2,689 | 298 | 11.1% | 0.672 | 0.243 | 0.114 | 0.111 | 0.782 | 0.144 |  |

**False positives / negatives** at the primary threshold (0.0806): means by confusion-matrix cell (first numeric inputs; full profile in the dashboard JSON and test_results.json).

| Cell | n | Mean predicted | age_ordinal | time_in_hospital | num_lab_procedures | num_procedures | num_medications | number_outpatient |
|---|---|---|---|---|---|---|---|---|
| TP | 1,349 | 0.176 | 6.30 | 5.00 | 45.16 | 1.25 | 17.45 | 0.48 |
| FP | 8,062 | 0.144 | 6.44 | 5.04 | 45.34 | 1.25 | 17.20 | 0.51 |
| TN | 5,193 | 0.057 | 5.48 | 3.19 | 38.26 | 1.46 | 13.65 | 0.14 |
| FN | 309 | 0.061 | 5.60 | 3.40 | 39.61 | 1.48 | 13.88 | 0.14 |

**All candidates on test (secondary, transparency only; uncalibrated, as compared on validation).** Non-selected candidates were refitted on TRAIN from their stored hyperparameters. CV mean = roc_auc on TRAIN.

| Candidate | CV mean (TRAIN) | Validation ROC-AUC | Reproduced | Test ROC-AUC | Test PR-AUC | Test Brier |
|---|---|---|---|---|---|---|
| catboost | 0.6704 | 0.6790 | yes | 0.672 (0.656-0.688) | 0.227 (0.204-0.253) | 0.2134 |
| lightgbm | 0.6721 | 0.6773 | yes | 0.671 (0.655-0.688) | 0.224 (0.199-0.251) | 0.2180 |
| logistic_regression | 0.6615 | 0.6717 | yes | 0.669 (0.654-0.685) | 0.212 (0.190-0.238) | 0.2257 |
| **random_forest** (selected) | 0.6704 | 0.6705 | yes | 0.669 (0.653-0.686) | 0.218 (0.193-0.246) | 0.2067 |
| xgboost | 0.6723 | 0.6777 | yes | 0.672 (0.656-0.689) | 0.222 (0.197-0.249) | 0.2169 |

Paired test difference, selected (`random_forest`) minus best alternative by CV (`xgboost`), uncalibrated: ROC-AUC -0.0032 (-0.0077-0.0015), PR-AUC -0.0037 (-0.0091-0.0012). Reported only; it does not change the selected model.

Figures: [module_c__readmit_30d_roc_pr.html](figures/module_c__readmit_30d_roc_pr.html), [module_c__readmit_30d_calibration.html](figures/module_c__readmit_30d_calibration.html), [module_c__readmit_30d_decision_curve.html](figures/module_c__readmit_30d_decision_curve.html), [module_c__readmit_30d_subgroups.html](figures/module_c__readmit_30d_subgroups.html)

### Module C extras

**Operating points, validation vs test** (thresholds unchanged):

| Point | Sens val | Sens test | PPV val | PPV test | Flagged val | Flagged test | Lift val | Lift test |
|---|---|---|---|---|---|---|---|---|
| primary | 0.800 | 0.814 | 0.148 | 0.143 | 63.0% | 63.1% | 1.27 | 1.29 |
| capacity | 0.388 | 0.367 | 0.226 | 0.210 | 20.0% | 19.5% | 1.94 | 1.89 |

**Three presentation tiers on test** (prevalence 11.1%):

| Tier | n | Share | Readmitted | Observed rate | PPV at or above | Validation observed rate |
|---|---|---|---|---|---|---|
| Lower risk | 5,502 | 36.9% | 309 | 0.056 | 0.111 | 0.063 |
| Average risk | 6,510 | 43.7% | 740 | 0.114 | 0.143 | 0.112 |
| High risk | 2,901 | 19.5% | 609 | 0.210 | 0.210 | 0.226 |

**What this does and does not show.** It shows how the readmission model ranks encounters of patients it never saw, from the same hospital database and period (UCI Diabetes 130-US hospitals, 1999-2008), with every bootstrap resampling patients. It is a patient-held-out split, not a temporal or external validation, and it says nothing about other hospitals, later years or coding systems. Discrimination is modest, so the operating points trade many false alerts for sensitivity. The tiers are presentation bands between two thresholds fixed on validation.
