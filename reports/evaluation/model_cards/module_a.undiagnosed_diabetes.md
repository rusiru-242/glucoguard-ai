# Model card: `module_a.undiagnosed_diabetes`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module A, label `undiagnosed_diabetes`, role: drives the recommend_lab_test flag; a prompt to test, not a diabetes prediction
- Model: logistic_regression with isotonic calibration
- Version: `module_a-undiagnosed_diabetes-logistic_regression-a0a207135d`
- Thresholds (chosen on validation, unchanged on test): primary 0.0325

## Intended use

Research and teaching: estimate, for an adult without diagnosed diabetes, whether their survey answers and measurements resemble those of people with an elevated HbA1c, as a prompt to consider a laboratory test.

## Not intended for

Diagnosing diabetes or prediabetes; replacing HbA1c / glucose testing; deciding treatment; people under 20, pregnant people or people already diagnosed or on diabetes medication; any population other than the US civilian non-institutional population sampled by NHANES.

## Data

NHANES 2011-2018 (train / validation, stratified 80/20) and the held-out 2021-2023 cycle (test). Label from a single HbA1c measurement (>= 5.7% elevated risk; >= 6.5% for the lab-test prompt). Glucose, HbA1c, insulin, eGFR and all diabetes questions are excluded as inputs.
 Test set: n = 4,826, positives = 128 (prevalence 2.7%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.826 (0.797-0.852); PR-AUC 0.092 (0.072-0.120); Brier 0.0248
- Validation ROC-AUC 0.796; drop to test -0.030 (-0.071 to 0.010)
- Calibration: observed/expected 0.95, slope 1.11, largest bin error 0.008 - no calibration flags

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.0325 | 0.820 (0.752-0.881) | 0.685 (0.671-0.698) | 0.066 (0.055-0.079) | 0.993 (0.990-0.995) | 32.8% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `age_group=60+`.

Groups with fewer than 30 positives (reported, not judged): `age_group=20-39`, `RIDRETH3=mexican_american`, `RIDRETH3=nh_asian`, `RIDRETH3=nh_black`, `RIDRETH3=other_hispanic`, `RIDRETH3=other_multi`, `bp_method=Missing`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Cross-sectional survey data: no validation of future risk. One HbA1c measurement is not a diagnosis. Age is top-coded at 80. The 2021-2023 cycle used a different BP method and a redesigned questionnaire. Survey-weighted results are point estimates only.

## Ethical considerations

Race/ethnicity is an input because it is associated with HbA1c in NHANES; it is not a biological cause, and subgroup performance is reported so gaps are visible. False reassurance (false negatives) is the main harm, so the threshold targets high sensitivity at the cost of many false positives.

## Figures

- [module_a__undiagnosed_diabetes_roc_pr.html](../figures/module_a__undiagnosed_diabetes_roc_pr.html)
- [module_a__undiagnosed_diabetes_calibration.html](../figures/module_a__undiagnosed_diabetes_calibration.html)
- [module_a__undiagnosed_diabetes_decision_curve.html](../figures/module_a__undiagnosed_diabetes_decision_curve.html)
- [module_a__undiagnosed_diabetes_subgroups.html](../figures/module_a__undiagnosed_diabetes_subgroups.html)

**Research prototype - not for clinical diagnosis.**
