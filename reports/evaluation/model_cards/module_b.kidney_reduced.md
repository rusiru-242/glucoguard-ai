# Model card: `module_b.kidney_reduced`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module B, label `kidney_disease`, role: primary_kidney
- Model: logistic_regression with sigmoid calibration
- Version: `module_b-kidney_reduced-logistic_regression-bb00641fc1`
- Thresholds (chosen on validation, unchanged on test): primary 0.3168

## Intended use

Research: describe how strongly a diagnosed patient's profile is associated with a complication indicator in NHANES data.

## Not intended for

Diagnosing or screening for the complication; predicting whether it will develop; deciding referral or treatment; people without diagnosed diabetes.

## Data

NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, stratified 64/16/20 split.
 Test set: n = 796, positives = 364 (prevalence 45.7%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.746 (0.711-0.781); PR-AUC 0.717 (0.670-0.764); Brier 0.2042
- Validation ROC-AUC 0.753; drop to test 0.007 (-0.050 to 0.064)
- Calibration: observed/expected 1.07, slope 0.90, largest bin error 0.129 - flags: max bin error 0.129 > 0.05 (bins with n >= 50)

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.3168 | 0.841 (0.803-0.877) | 0.500 (0.454-0.549) | 0.586 (0.546-0.624) | 0.788 (0.741-0.833) | 65.6% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `age_group=40-59`, `race=mexican_american`.

Groups with fewer than 30 positives (reported, not judged): `age_group=20-39`, `race=other_hispanic`, `race=other_multi`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Labels are present at the survey visit (cross-sectional): associations, not forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically while training used auscultation.

## Ethical considerations

Outputs could be misread as a diagnosis; the interface must show the disclaimer. Subgroup results are reported, including groups too small to judge.

## Figures

- [module_b__kidney_reduced_roc_pr.html](../figures/module_b__kidney_reduced_roc_pr.html)
- [module_b__kidney_reduced_calibration.html](../figures/module_b__kidney_reduced_calibration.html)
- [module_b__kidney_reduced_decision_curve.html](../figures/module_b__kidney_reduced_decision_curve.html)
- [module_b__kidney_reduced_subgroups.html](../figures/module_b__kidney_reduced_subgroups.html)

**Research prototype - not for clinical diagnosis.**
