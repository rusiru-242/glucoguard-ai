# Model card: `module_b.neuropathy`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module B, label `peripheral_neuropathy`, role: primary
- Model: logistic_regression with sigmoid calibration
- Version: `module_b-neuropathy-logistic_regression-6d1f81cbde`
- Thresholds (chosen on validation, unchanged on test): primary 0.2905

## Intended use

Research: describe how strongly a diagnosed patient's profile is associated with a complication indicator in NHANES data.

## Not intended for

Diagnosing or screening for the complication; predicting whether it will develop; deciding referral or treatment; people without diagnosed diabetes.

## Data

NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, stratified 64/16/20 split.
 Test set: n = 219, positives = 69 (prevalence 31.5%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.664 (0.584-0.743); PR-AUC 0.503 (0.398-0.631); Brier 0.1994
- Validation ROC-AUC 0.759; drop to test 0.096 (-0.006 to 0.204) - **flagged (> 0.05)**
- Calibration: observed/expected 1.01, slope 1.09, largest bin error 0.010 - no calibration flags

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.2905 | 0.681 (0.571-0.797) | 0.547 (0.470-0.627) | 0.409 (0.325-0.500) | 0.788 (0.713-0.865) | 52.5% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): none.

Groups with fewer than 30 positives (reported, not judged): `RIAGENDR=female`, `age_group=40-59`, `race=mexican_american`, `race=nh_black`, `race=nh_white`, `race=other_hispanic`, `race=other_multi`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Labels are present at the survey visit (cross-sectional): associations, not forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically while training used auscultation.

## Ethical considerations

Outputs could be misread as a diagnosis; the interface must show the disclaimer. Subgroup results are reported, including groups too small to judge.

## Figures

- [module_b__neuropathy_roc_pr.html](../figures/module_b__neuropathy_roc_pr.html)
- [module_b__neuropathy_calibration.html](../figures/module_b__neuropathy_calibration.html)
- [module_b__neuropathy_decision_curve.html](../figures/module_b__neuropathy_decision_curve.html)
- [module_b__neuropathy_subgroups.html](../figures/module_b__neuropathy_subgroups.html)

**Research prototype - not for clinical diagnosis.**
