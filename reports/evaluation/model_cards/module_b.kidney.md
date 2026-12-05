# Model card: `module_b.kidney`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module B, label `kidney_disease`, role: secondary_kidney
- Model: logistic_regression with sigmoid calibration
- Version: `module_b-kidney-logistic_regression-aa3ae4c232`
- Thresholds (chosen on validation, unchanged on test): primary 0.3147

## Intended use

Research: describe how strongly a diagnosed patient's profile is associated with a complication indicator in NHANES data.

## Not intended for

Diagnosing or screening for the complication; predicting whether it will develop; deciding referral or treatment; people without diagnosed diabetes.

## Data

NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, stratified 64/16/20 split.
 Test set: n = 796, positives = 364 (prevalence 45.7%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.801 (0.769-0.831); PR-AUC 0.795 (0.756-0.832); Brier 0.1794
- Validation ROC-AUC 0.801; drop to test -0.000 (-0.055 to 0.050)
- Calibration: observed/expected 1.01, slope 0.87, largest bin error 0.104 - flags: max bin error 0.104 > 0.05 (bins with n >= 50)

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.3147 | 0.838 (0.798-0.872) | 0.583 (0.538-0.631) | 0.629 (0.585-0.667) | 0.810 (0.766-0.852) | 60.9% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `race=mexican_american`.

Groups with fewer than 30 positives (reported, not judged): `age_group=20-39`, `race=other_hispanic`, `race=other_multi`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Labels are present at the survey visit (cross-sectional): associations, not forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically while training used auscultation.

## Ethical considerations

Outputs could be misread as a diagnosis; the interface must show the disclaimer. Subgroup results are reported, including groups too small to judge.

## Figures

- [module_b__kidney_roc_pr.html](../figures/module_b__kidney_roc_pr.html)
- [module_b__kidney_calibration.html](../figures/module_b__kidney_calibration.html)
- [module_b__kidney_decision_curve.html](../figures/module_b__kidney_decision_curve.html)
- [module_b__kidney_subgroups.html](../figures/module_b__kidney_subgroups.html)

**Research prototype - not for clinical diagnosis.**
