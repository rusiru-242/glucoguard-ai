# Model card: `module_b.cardiovascular`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module B, label `cvd_any`, role: primary
- Model: logistic_regression with sigmoid calibration
- Version: `module_b-cardiovascular-logistic_regression-4846af79f4`
- Thresholds (chosen on validation, unchanged on test): primary 0.2194

## Intended use

Research: describe how strongly a diagnosed patient's profile is associated with a complication indicator in NHANES data.

## Not intended for

Diagnosing or screening for the complication; predicting whether it will develop; deciding referral or treatment; people without diagnosed diabetes.

## Data

NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, stratified 64/16/20 split.
 Test set: n = 870, positives = 272 (prevalence 31.3%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.712 (0.677-0.750); PR-AUC 0.506 (0.451-0.571); Brier 0.1914
- Validation ROC-AUC 0.739; drop to test 0.027 (-0.034 to 0.089)
- Calibration: observed/expected 1.09, slope 0.87, largest bin error 0.079 - flags: max bin error 0.079 > 0.05 (bins with n >= 50)

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.2194 | 0.776 (0.726-0.824) | 0.527 (0.485-0.565) | 0.427 (0.386-0.472) | 0.838 (0.800-0.872) | 56.8% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `age_group=60+`.

Groups with fewer than 30 positives (reported, not judged): `age_group=20-39`, `race=mexican_american`, `race=nh_asian`, `race=other_hispanic`, `race=other_multi`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Labels are present at the survey visit (cross-sectional): associations, not forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically while training used auscultation.

## Ethical considerations

Outputs could be misread as a diagnosis; the interface must show the disclaimer. Subgroup results are reported, including groups too small to judge.

## Figures

- [module_b__cardiovascular_roc_pr.html](../figures/module_b__cardiovascular_roc_pr.html)
- [module_b__cardiovascular_calibration.html](../figures/module_b__cardiovascular_calibration.html)
- [module_b__cardiovascular_decision_curve.html](../figures/module_b__cardiovascular_decision_curve.html)
- [module_b__cardiovascular_subgroups.html](../figures/module_b__cardiovascular_subgroups.html)

**Research prototype - not for clinical diagnosis.**
