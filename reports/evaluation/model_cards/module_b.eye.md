# Model card: `module_b.eye`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module B, label `retinopathy`, role: primary
- Model: logistic_regression with sigmoid calibration
- Version: `module_b-eye-logistic_regression-81e7af96f4`
- Thresholds (chosen on validation, unchanged on test): primary 0.1445

## Intended use

Research: describe how strongly a diagnosed patient's profile is associated with a complication indicator in NHANES data.

## Not intended for

Diagnosing or screening for the complication; predicting whether it will develop; deciding referral or treatment; people without diagnosed diabetes.

## Data

NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, stratified 64/16/20 split.
 Test set: n = 867, positives = 175 (prevalence 20.2%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.666 (0.617-0.710); PR-AUC 0.357 (0.292-0.427); Brier 0.1511
- Validation ROC-AUC 0.637; drop to test -0.029 (-0.112 to 0.052)
- Calibration: observed/expected 0.92, slope 0.93, largest bin error 0.035 - no calibration flags

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.1445 | 0.823 (0.760-0.876) | 0.324 (0.289-0.359) | 0.235 (0.201-0.270) | 0.878 (0.838-0.918) | 70.6% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `race=nh_black`.

Groups with fewer than 30 positives (reported, not judged): `age_group=20-39`, `race=mexican_american`, `race=nh_asian`, `race=other_hispanic`, `race=other_multi`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Labels are present at the survey visit (cross-sectional): associations, not forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically while training used auscultation.

## Ethical considerations

Outputs could be misread as a diagnosis; the interface must show the disclaimer. Subgroup results are reported, including groups too small to judge.

## Figures

- [module_b__eye_roc_pr.html](../figures/module_b__eye_roc_pr.html)
- [module_b__eye_calibration.html](../figures/module_b__eye_calibration.html)
- [module_b__eye_decision_curve.html](../figures/module_b__eye_decision_curve.html)
- [module_b__eye_subgroups.html](../figures/module_b__eye_subgroups.html)

**Research prototype - not for clinical diagnosis.**
