# Model card: `module_a.elevated_risk`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module A, label `elevated_risk`, role: primary
- Model: logistic_regression with isotonic calibration
- Version: `module_a-elevated_risk-logistic_regression-a0a207135d`
- Thresholds (chosen on validation, unchanged on test): primary 0.3045

## Intended use

Research and teaching: estimate, for an adult without diagnosed diabetes, whether their survey answers and measurements resemble those of people with an elevated HbA1c, as a prompt to consider a laboratory test.

## Not intended for

Diagnosing diabetes or prediabetes; replacing HbA1c / glucose testing; deciding treatment; people under 20, pregnant people or people already diagnosed or on diabetes medication; any population other than the US civilian non-institutional population sampled by NHANES.

## Data

NHANES 2011-2018 (train / validation, stratified 80/20) and the held-out 2021-2023 cycle (test). Label from a single HbA1c measurement (>= 5.7% elevated risk; >= 6.5% for the lab-test prompt). Glucose, HbA1c, insulin, eGFR and all diabetes questions are excluded as inputs.
 Test set: n = 4,826, positives = 1,474 (prevalence 30.5%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.770 (0.756-0.784); PR-AUC 0.549 (0.524-0.576); Brier 0.1729
- Validation ROC-AUC 0.774; drop to test 0.004 (-0.016 to 0.026)
- Calibration: observed/expected 0.94, slope 0.98, largest bin error 0.096 - flags: max bin error 0.096 > 0.05 (bins with n >= 50)

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.3045 | 0.798 (0.777-0.820) | 0.609 (0.592-0.626) | 0.473 (0.452-0.492) | 0.873 (0.859-0.887) | 51.5% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `age_group=60+`, `RIDRETH3=nh_black`.

Groups with fewer than 30 positives (reported, not judged): none.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Cross-sectional survey data: no validation of future risk. One HbA1c measurement is not a diagnosis. Age is top-coded at 80. The 2021-2023 cycle used a different BP method and a redesigned questionnaire. Survey-weighted results are point estimates only.

## Ethical considerations

Race/ethnicity is an input because it is associated with HbA1c in NHANES; it is not a biological cause, and subgroup performance is reported so gaps are visible. False reassurance (false negatives) is the main harm, so the threshold targets high sensitivity at the cost of many false positives.

## Figures

- [module_a__elevated_risk_roc_pr.html](../figures/module_a__elevated_risk_roc_pr.html)
- [module_a__elevated_risk_calibration.html](../figures/module_a__elevated_risk_calibration.html)
- [module_a__elevated_risk_decision_curve.html](../figures/module_a__elevated_risk_decision_curve.html)
- [module_a__elevated_risk_subgroups.html](../figures/module_a__elevated_risk_subgroups.html)

**Research prototype - not for clinical diagnosis.**
