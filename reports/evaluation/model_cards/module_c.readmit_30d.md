# Model card: `module_c.readmit_30d`

**Research prototype - not for clinical diagnosis.**

## Model details

- Module C, label `readmit_30d`, role: primary
- Model: random_forest with sigmoid calibration
- Version: `module_c-readmit_30d-c48b492a58`
- Thresholds (chosen on validation, unchanged on test): primary 0.0806, capacity 0.1604

## Intended use

Research: rank hospitalised patients with diabetes at discharge by estimated 30-day readmission risk, to study how a follow-up list could be prioritised.

## Not intended for

Deciding discharge, treatment or access to care; use outside the source hospital network or period; patients discharged to hospice or who died.

## Data

UCI Diabetes 130-US hospitals (1999-2008), encounters split 70/15/15 by patient, so no patient appears in more than one split. Label: readmitted within 30 days.
 Test set: n = 14,913, positives = 1,658 (prevalence 11.1%).

## Metrics (held-out test set, 95% bootstrap CIs)

- ROC-AUC 0.669 (0.653-0.686); PR-AUC 0.218 (0.193-0.246); Brier 0.0945
- Validation ROC-AUC 0.671; drop to test 0.001 (-0.022 to 0.022)
- Calibration: observed/expected 0.97, slope 1.00, largest bin error 0.075 - flags: max bin error 0.075 > 0.05 (bins with n >= 50)

| Operating point | Threshold | Sensitivity | Specificity | PPV | NPV | Flagged |
|---|---|---|---|---|---|---|
| primary | 0.0806 | 0.814 (0.794-0.833) | 0.392 (0.383-0.401) | 0.143 (0.135-0.152) | 0.944 (0.938-0.950) | 63.1% |
| capacity | 0.1604 | 0.367 (0.336-0.401) | 0.827 (0.819-0.836) | 0.210 (0.192-0.230) | 0.913 (0.908-0.918) | 19.5% |

## Subgroups

Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): `age_band=[90-100)`.

Groups with fewer than 30 positives (reported, not judged): `age_band=[0-10)`, `age_band=[10-20)`, `race=Asian`, `race=Other`, `admission_type=Newborn`, `admission_type=Not Mapped`, `admission_type=Trauma Center`.

Full table: reports/evaluation/final_evaluation_report.md.

## Limitations

Modest discrimination. Patient-held-out split from the same period and network, not a temporal or external validation. Readmissions outside the network are not observed. Diagnoses are ICD-9 groups.

## Ethical considerations

Payer and race are inputs; models of utilisation can encode access to care rather than need, so ranking should not reduce care for low-scored patients. Subgroup results are reported.

## Figures

- [module_c__readmit_30d_roc_pr.html](../figures/module_c__readmit_30d_roc_pr.html)
- [module_c__readmit_30d_calibration.html](../figures/module_c__readmit_30d_calibration.html)
- [module_c__readmit_30d_decision_curve.html](../figures/module_c__readmit_30d_decision_curve.html)
- [module_c__readmit_30d_subgroups.html](../figures/module_c__readmit_30d_subgroups.html)

**Research prototype - not for clinical diagnosis.**
