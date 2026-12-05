# GlucoGuard AI - Phase 08 explainable AI (SHAP)

> **Research prototype - not a clinical diagnosis tool.** SHAP values describe how each model uses its inputs. They are not causal effects and say nothing about what would happen if a value changed.

## Method

- **Data.** Background: a fixed, seeded sample of at most 500 labelled TRAIN rows per model (row positions and hashes in `models/<module>/<model>/xai_background.json`). Global summaries: VALIDATION rows. No test split is read; no model is retrained or retuned.
- **Explainers.** Logistic regression: `shap.LinearExplainer` (interventional: contribution = coefficient x (value - background mean) on the preprocessed columns). Random forest: `shap.TreeExplainer`, interventional, with the same background.
- **What is explained.** The base model before calibration: log-odds for logistic regression, probability for the random forest (a forest's log-odds is not additive over trees, so the probability - the forest's own output - is explained). Sigmoid and isotonic calibration are monotonic (non-decreasing), so they keep the order of patients and the direction of every contribution; SHAP values are not in calibrated-probability units.
- **Original features.** One-hot and missing-indicator columns are summed back to the feature they came from (e.g. every race/ethnicity column -> Race/ethnicity). SHAP values are additive, so the sum is the feature's total contribution.
- **Additivity.** For every explained row, base value + sum of SHAP values equals the explained model output within 1e-4; a violation stops the run.
- **Sanity checks.** Permutation importance on all VALIDATION rows (drop in ROC-AUC of the base model when one original feature is shuffled; 5 seeded shuffles). For logistic regression also |coefficient x SD of the preprocessed column|, summed per feature. Agreement = Spearman rank correlation over all features, and the overlap of the top 5.

## Summary: top 5 features per model (mean abs SHAP, VALIDATION)

| Model | Top 5 features | Spearman vs permutation | Top-5 overlap | Spearman vs std. coef. |
|---|---|---|---|---|
| `module_a.elevated_risk` | Age, Race/ethnicity, HDL cholesterol, BMI, Waist-to-height ratio | 0.83 | 5/5 | 0.95 |
| `module_a.undiagnosed_diabetes` | Age, Race/ethnicity, HDL cholesterol, Drinks per drinking day, Alcohol in the past year | 0.79 | 5/5 | 0.74 |
| `module_b.kidney_reduced` | Age, Systolic blood pressure, HbA1c, Waist circumference, Years since diabetes diagnosis | 0.66 | 3/5 | 0.84 |
| `module_b.kidney` | Blood urea nitrogen (BUN), Uric acid, Systolic blood pressure, HbA1c, Age | 0.78 | 4/5 | 0.96 |
| `module_b.cardiovascular` | Age, Family income-to-poverty ratio, Diabetes treatment, Years since diabetes diagnosis, Race/ethnicity | 0.65 | 2/5 | 0.89 |
| `module_b.eye` | Diabetes treatment, Systolic blood pressure, Years since diabetes diagnosis, Diastolic blood pressure, Sex | 0.79 | 5/5 | 0.94 |
| `module_b.neuropathy` | Age, Diabetes treatment, Waist circumference, Sex, Race/ethnicity | 0.69 | 3/5 | 0.89 |
| `module_c.readmit_30d` | Discharge destination, Inpatient admissions in prior year, All visits in prior year, Number of diagnoses, Age band | 0.86 | 3/5 | n/a |

## How to read this report

- **Mean |SHAP|** ranks features by how much they move the model's output on average, in either direction. **Mean SHAP** is close to zero by construction (the background is the average profile).
- **Correlated or derived features share credit.** BMI, waist, waist-to-height ratio and BMI category carry overlapping information; SHAP splits the credit between them, while shuffling one of them (permutation) costs little because the others remain. This is the usual reason for a large rank gap.
- **Permutation importance can be near zero or negative** for a feature the model uses when the shuffled column changes the ranking of patients very little; small negative values are noise.
- These are associations inside each model. NHANES labels are cross-sectional and the readmission data are from 1999-2008; nothing here is a causal or clinical finding.

## Models

### `module_a.elevated_risk` (primary)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 3,457 of 3,457 VALIDATION rows; base value -0.2680; largest additivity gap 1.3e-15. Permutation baseline ROC-AUC 0.775 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Age | 0.7334 | +0.0443 | 0.1294 ± 0.0057 (#1) | 0.861 (#1) | 0.0% |
| 2 | Race/ethnicity | 0.3903 | +0.0139 | 0.0342 ± 0.0032 (#2) | 0.708 (#2) | 0.0% |
| 3 | HDL cholesterol | 0.1817 | -0.0082 | 0.0080 ± 0.0027 (#4) | 0.242 (#3) | 1.4% |
| 4 | BMI | 0.1436 | -0.0056 | 0.0085 ± 0.0014 (#3) | 0.214 (#5) | 1.2% |
| 5 | Waist-to-height ratio | 0.1388 | +0.0007 | 0.0071 ± 0.0017 (#5) | 0.208 (#6) | 5.1% |
| 6 | Blood pressure medication | 0.1371 | -0.0032 | 0.0040 ± 0.0006 (#7) | 0.216 (#4) | 0.3% |
| 7 | Non-HDL cholesterol | 0.1154 | +0.0016 | 0.0047 ± 0.0011 (#6) | 0.154 (#13) | 1.4% |
| 8 | Told of high blood pressure | 0.1038 | +0.0064 | 0.0012 ± 0.0013 (#15) | 0.180 (#7) | 0.2% |
| 9 | Smoking | 0.1037 | -0.0018 | 0.0030 ± 0.0010 (#10) | 0.180 (#8) | 0.1% |
| 10 | Weight | 0.0976 | -0.0036 | 0.0031 ± 0.0015 (#8) | 0.156 (#12) | 1.1% |

**Agreement.** SHAP vs permutation: Spearman 0.83 over 27 features, top-5 overlap 5/5. SHAP vs standardised coefficients: Spearman 0.95, top-5 overlap 4/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Told of high blood pressure: SHAP #8, permutation #15 - related to Blood pressure medication (r = 0.79), High blood pressure (measured or treated) (derived); its permutation drop is within 2 SD of zero (noisy).
- Height: SHAP #17, permutation #9 - related to Waist-to-height ratio (derived).
- Non-HDL cholesterol: SHAP #7, std. coefficient #13 - related to Total cholesterol (derived; r = 0.91), HDL cholesterol (derived).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 993 | yes | Age (1.142, overall #1), Race/ethnicity (0.397, overall #2), Blood pressure medication (0.195, overall #6), HDL cholesterol (0.182, overall #3), BMI (0.129, overall #4) |
| Non-Hispanic Black | 757 | yes | Age (0.705, overall #1), Race/ethnicity (0.628, overall #2), HDL cholesterol (0.182, overall #3), BMI (0.162, overall #4), Waist-to-height ratio (0.155, overall #5) |
| Mexican American | 454 | no | Age (0.681, overall #1), HDL cholesterol (0.165, overall #3), Waist-to-height ratio (0.127, overall #5), Blood pressure medication (0.123, overall #6), BMI (0.122, overall #4) |

Figures: [shap_bar.html](module_a.elevated_risk/shap_bar.html), [shap_beeswarm.html](module_a.elevated_risk/shap_beeswarm.html), [dependence_1_RIDAGEYR.html](module_a.elevated_risk/dependence_1_RIDAGEYR.html), [dependence_2_RIDRETH3.html](module_a.elevated_risk/dependence_2_RIDRETH3.html), [dependence_3_LBDHDD.html](module_a.elevated_risk/dependence_3_LBDHDD.html), [dependence_4_BMXBMI.html](module_a.elevated_risk/dependence_4_BMXBMI.html), [dependence_5_waist_height_ratio.html](module_a.elevated_risk/dependence_5_waist_height_ratio.html)

### `module_a.undiagnosed_diabetes` (lab_test_prompt)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 3,457 of 3,457 VALIDATION rows; base value -1.0800; largest additivity gap 2.7e-15. Permutation baseline ROC-AUC 0.798 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Age | 0.8254 | +0.0498 | 0.0639 ± 0.0096 (#1) | 0.969 (#2) | 0.0% |
| 2 | Race/ethnicity | 0.5553 | +0.0175 | 0.0379 ± 0.0094 (#2) | 1.030 (#1) | 0.0% |
| 3 | HDL cholesterol | 0.3889 | -0.0175 | 0.0341 ± 0.0046 (#3) | 0.524 (#5) | 1.4% |
| 4 | Drinks per drinking day | 0.3644 | -0.0290 | 0.0292 ± 0.0055 (#4) | 0.873 (#3) | 8.7% |
| 5 | Alcohol in the past year | 0.3336 | +0.0214 | 0.0218 ± 0.0056 (#5) | 0.638 (#4) | 8.6% |
| 6 | Waist-to-height ratio | 0.2660 | -0.0085 | 0.0206 ± 0.0057 (#6) | 0.470 (#6) | 5.1% |
| 7 | Waist circumference | 0.2570 | +0.0015 | 0.0175 ± 0.0048 (#7) | 0.441 (#7) | 5.1% |
| 8 | Age group | 0.1777 | +0.0024 | 0.0074 ± 0.0029 (#10) | 0.260 (#14) | 0.0% |
| 9 | Non-HDL cholesterol | 0.1737 | +0.0023 | 0.0124 ± 0.0020 (#9) | 0.243 (#16) | 1.4% |
| 10 | Weight | 0.1706 | -0.0048 | 0.0068 ± 0.0013 (#12) | 0.297 (#11) | 1.1% |

**Agreement.** SHAP vs permutation: Spearman 0.79 over 27 features, top-5 overlap 5/5. SHAP vs standardised coefficients: Spearman 0.74, top-5 overlap 5/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Serum creatinine: SHAP #13, permutation #8.
- Age group: SHAP #8, std. coefficient #14 - related to Age (derived).
- Non-HDL cholesterol: SHAP #9, std. coefficient #16 - related to Total cholesterol (derived; r = 0.91), HDL cholesterol (derived).
- Height: SHAP #18, std. coefficient #8 - related to Waist-to-height ratio (derived).
- BMI: SHAP #24, std. coefficient #10 - related to Waist circumference (r = 0.91), Weight (r = 0.86), Waist-to-height ratio (r = 0.91), BMI category (derived).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 993 | yes | Age (1.285, overall #1), Race/ethnicity (0.560, overall #2), HDL cholesterol (0.390, overall #3), Alcohol in the past year (0.278, overall #5), Waist circumference (0.248, overall #7) |
| Non-Hispanic Black | 757 | no | Age (0.794, overall #1), Race/ethnicity (0.678, overall #2), HDL cholesterol (0.391, overall #3), Drinks per drinking day (0.336, overall #4), Alcohol in the past year (0.331, overall #5) |
| Mexican American | 454 | no | Age (0.767, overall #1), Drinks per drinking day (0.413, overall #4), HDL cholesterol (0.354, overall #3), Alcohol in the past year (0.309, overall #5), Waist-to-height ratio (0.225, overall #6) |

Figures: [shap_bar.html](module_a.undiagnosed_diabetes/shap_bar.html), [shap_beeswarm.html](module_a.undiagnosed_diabetes/shap_beeswarm.html), [dependence_1_RIDAGEYR.html](module_a.undiagnosed_diabetes/dependence_1_RIDAGEYR.html), [dependence_2_RIDRETH3.html](module_a.undiagnosed_diabetes/dependence_2_RIDRETH3.html), [dependence_3_LBDHDD.html](module_a.undiagnosed_diabetes/dependence_3_LBDHDD.html), [dependence_4_drinks_per_day.html](module_a.undiagnosed_diabetes/dependence_4_drinks_per_day.html), [dependence_5_alcohol_past_year.html](module_a.undiagnosed_diabetes/dependence_5_alcohol_past_year.html)

### `module_b.kidney_reduced` (primary_kidney)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 413 of 413 VALIDATION rows; base value -0.0971; largest additivity gap 2.7e-15. Permutation baseline ROC-AUC 0.753 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Age | 0.3774 | +0.0162 | 0.0654 ± 0.0102 (#1) | 0.465 (#1) | 0.0% |
| 2 | Systolic blood pressure | 0.2645 | -0.0202 | 0.0440 ± 0.0117 (#2) | 0.382 (#2) | 2.7% |
| 3 | HbA1c | 0.1856 | -0.0031 | 0.0215 ± 0.0066 (#3) | 0.253 (#7) | 1.7% |
| 4 | Waist circumference | 0.1790 | +0.0104 | -0.0014 ± 0.0059 (#15) | 0.301 (#5) | 7.5% |
| 5 | Years since diabetes diagnosis | 0.1726 | -0.0065 | 0.0090 ± 0.0081 (#7) | 0.270 (#6) | 1.0% |
| 6 | Race/ethnicity | 0.1667 | -0.0109 | 0.0090 ± 0.0047 (#8) | 0.340 (#3) | 0.0% |
| 7 | Family income-to-poverty ratio | 0.1578 | -0.0036 | 0.0095 ± 0.0056 (#5) | 0.246 (#9) | 7.7% |
| 8 | Diabetes treatment | 0.1517 | -0.0035 | 0.0093 ± 0.0055 (#6) | 0.248 (#8) | 0.0% |
| 9 | High blood pressure (measured or treated) | 0.1496 | +0.0096 | 0.0191 ± 0.0076 (#4) | 0.225 (#11) | 1.0% |
| 10 | HDL cholesterol | 0.1010 | -0.0102 | 0.0033 ± 0.0077 (#11) | 0.315 (#4) | 1.9% |

**Agreement.** SHAP vs permutation: Spearman 0.66 over 15 features, top-5 overlap 3/5. SHAP vs standardised coefficients: Spearman 0.84, top-5 overlap 3/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Waist circumference: SHAP #4, permutation #15 - related to BMI (r = 0.89); its permutation drop is within 2 SD of zero (noisy); 7.5% missing.
- High blood pressure (measured or treated): SHAP #9, permutation #4 - related to Systolic blood pressure (derived), Diastolic blood pressure (derived).
- HDL cholesterol: SHAP #10, std. coefficient #4.

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 256 | no | Age (0.319, overall #1), Systolic blood pressure (0.250, overall #2), Years since diabetes diagnosis (0.182, overall #5), Race/ethnicity (0.167, overall #6), Waist circumference (0.163, overall #4) |
| Non-Hispanic Black | 114 | no | Age (0.363, overall #1), Systolic blood pressure (0.267, overall #2), HbA1c (0.221, overall #3), Race/ethnicity (0.181, overall #6), Years since diabetes diagnosis (0.170, overall #5) |
| Mexican American | 68 | yes | Age (0.358, overall #1), Systolic blood pressure (0.272, overall #2), HbA1c (0.205, overall #3), Race/ethnicity (0.191, overall #6), Years since diabetes diagnosis (0.180, overall #5) |
| age_group=40-59 (Phase 07 flag) | 129 | yes | Age (0.365, overall #1), Systolic blood pressure (0.282, overall #2), HbA1c (0.223, overall #3), Waist circumference (0.194, overall #4), High blood pressure (measured or treated) (0.176, overall #9) |

Figures: [shap_bar.html](module_b.kidney_reduced/shap_bar.html), [shap_beeswarm.html](module_b.kidney_reduced/shap_beeswarm.html), [dependence_1_RIDAGEYR.html](module_b.kidney_reduced/dependence_1_RIDAGEYR.html), [dependence_2_sbp_mean.html](module_b.kidney_reduced/dependence_2_sbp_mean.html), [dependence_3_LBXGH.html](module_b.kidney_reduced/dependence_3_LBXGH.html), [dependence_4_BMXWAIST.html](module_b.kidney_reduced/dependence_4_BMXWAIST.html), [dependence_5_diabetes_duration.html](module_b.kidney_reduced/dependence_5_diabetes_duration.html)

### `module_b.kidney` (secondary_kidney)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 413 of 413 VALIDATION rows; base value -0.0054; largest additivity gap 1.8e-15. Permutation baseline ROC-AUC 0.801 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Blood urea nitrogen (BUN) | 0.5207 | -0.0210 | 0.0985 ± 0.0138 (#1) | 0.880 (#1) | 2.2% |
| 2 | Uric acid | 0.3155 | -0.0100 | 0.0205 ± 0.0062 (#4) | 0.557 (#2) | 2.2% |
| 3 | Systolic blood pressure | 0.2845 | -0.0216 | 0.0322 ± 0.0089 (#2) | 0.415 (#3) | 2.7% |
| 4 | HbA1c | 0.2582 | -0.0041 | 0.0240 ± 0.0076 (#3) | 0.358 (#4) | 1.7% |
| 5 | Age | 0.2483 | +0.0107 | 0.0109 ± 0.0053 (#6) | 0.306 (#5) | 0.0% |
| 6 | Family income-to-poverty ratio | 0.1737 | -0.0045 | 0.0074 ± 0.0028 (#7) | 0.268 (#7) | 7.7% |
| 7 | Waist circumference | 0.1616 | +0.0098 | -0.0045 ± 0.0057 (#17) | 0.266 (#8) | 7.5% |
| 8 | Years since diabetes diagnosis | 0.1378 | -0.0048 | 0.0030 ± 0.0037 (#10) | 0.197 (#9) | 1.0% |
| 9 | Race/ethnicity | 0.1312 | -0.0102 | 0.0033 ± 0.0038 (#9) | 0.272 (#6) | 0.0% |
| 10 | High blood pressure (measured or treated) | 0.1023 | +0.0063 | 0.0114 ± 0.0029 (#5) | 0.192 (#10) | 1.0% |

**Agreement.** SHAP vs permutation: Spearman 0.78 over 17 features, top-5 overlap 4/5. SHAP vs standardised coefficients: Spearman 0.96, top-5 overlap 5/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Waist circumference: SHAP #7, permutation #17 - related to BMI (r = 0.89); its permutation drop is within 2 SD of zero (noisy); 7.5% missing.
- High blood pressure (measured or treated): SHAP #10, permutation #5 - related to Systolic blood pressure (derived), Diastolic blood pressure (derived).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 256 | no | Blood urea nitrogen (BUN) (0.530, overall #1), Uric acid (0.319, overall #2), Systolic blood pressure (0.268, overall #3), HbA1c (0.221, overall #4), Age (0.210, overall #5) |
| Non-Hispanic Black | 114 | no | Blood urea nitrogen (BUN) (0.566, overall #1), Uric acid (0.350, overall #2), HbA1c (0.309, overall #4), Systolic blood pressure (0.287, overall #3), Age (0.239, overall #5) |
| Mexican American | 68 | yes | Blood urea nitrogen (BUN) (0.462, overall #1), Uric acid (0.320, overall #2), Systolic blood pressure (0.293, overall #3), HbA1c (0.283, overall #4), Age (0.236, overall #5) |

Figures: [shap_bar.html](module_b.kidney/shap_bar.html), [shap_beeswarm.html](module_b.kidney/shap_beeswarm.html), [dependence_1_LBXSBU.html](module_b.kidney/dependence_1_LBXSBU.html), [dependence_2_LBXSUA.html](module_b.kidney/dependence_2_LBXSUA.html), [dependence_3_sbp_mean.html](module_b.kidney/dependence_3_sbp_mean.html), [dependence_4_LBXGH.html](module_b.kidney/dependence_4_LBXGH.html), [dependence_5_RIDAGEYR.html](module_b.kidney/dependence_5_RIDAGEYR.html)

### `module_b.cardiovascular` (primary)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 451 of 451 VALIDATION rows; base value -0.1821; largest additivity gap 6.7e-16. Permutation baseline ROC-AUC 0.739 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Age | 0.4095 | +0.0069 | 0.1037 ± 0.0293 (#1) | 0.512 (#1) | 0.0% |
| 2 | Family income-to-poverty ratio | 0.1974 | +0.0107 | 0.0114 ± 0.0082 (#5) | 0.272 (#5) | 10.4% |
| 3 | Diabetes treatment | 0.1942 | +0.0014 | 0.0081 ± 0.0057 (#7) | 0.281 (#4) | 0.0% |
| 4 | Years since diabetes diagnosis | 0.1638 | -0.0152 | 0.0087 ± 0.0077 (#6) | 0.236 (#8) | 1.6% |
| 5 | Race/ethnicity | 0.1626 | +0.0124 | 0.0031 ± 0.0071 (#11) | 0.308 (#2) | 0.0% |
| 6 | HDL cholesterol | 0.1561 | -0.0154 | 0.0215 ± 0.0117 (#2) | 0.238 (#7) | 10.4% |
| 7 | High blood pressure (measured or treated) | 0.1519 | -0.0047 | 0.0165 ± 0.0037 (#3) | 0.293 (#3) | 2.0% |
| 8 | Diastolic blood pressure | 0.1425 | -0.0139 | -0.0008 ± 0.0041 (#15) | 0.242 (#6) | 8.4% |
| 9 | BMI | 0.1118 | -0.0058 | 0.0129 ± 0.0042 (#4) | 0.179 (#9) | 5.8% |
| 10 | Waist circumference | 0.0813 | +0.0067 | 0.0065 ± 0.0032 (#8) | 0.141 (#10) | 14.0% |

**Agreement.** SHAP vs permutation: Spearman 0.65 over 15 features, top-5 overlap 2/5. SHAP vs standardised coefficients: Spearman 0.89, top-5 overlap 4/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Race/ethnicity: SHAP #5, permutation #11 - its permutation drop is within 2 SD of zero (noisy).
- Diastolic blood pressure: SHAP #8, permutation #15 - related to High blood pressure (measured or treated) (derived); its permutation drop is within 2 SD of zero (noisy); 8.4% missing.
- BMI: SHAP #9, permutation #4 - related to Waist circumference (r = 0.90); 5.8% missing.

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 281 | yes | Age (0.339, overall #1), Diabetes treatment (0.197, overall #3), Family income-to-poverty ratio (0.187, overall #2), Years since diabetes diagnosis (0.168, overall #4), HDL cholesterol (0.167, overall #6) |
| Non-Hispanic Black | 117 | no | Age (0.372, overall #1), Diabetes treatment (0.208, overall #3), HDL cholesterol (0.189, overall #6), Years since diabetes diagnosis (0.173, overall #4), Family income-to-poverty ratio (0.172, overall #2) |
| Mexican American | 80 | no | Age (0.375, overall #1), Race/ethnicity (0.306, overall #5), Diabetes treatment (0.177, overall #3), Family income-to-poverty ratio (0.174, overall #2), High blood pressure (measured or treated) (0.172, overall #7) |

Figures: [shap_bar.html](module_b.cardiovascular/shap_bar.html), [shap_beeswarm.html](module_b.cardiovascular/shap_beeswarm.html), [dependence_1_RIDAGEYR.html](module_b.cardiovascular/dependence_1_RIDAGEYR.html), [dependence_2_INDFMPIR.html](module_b.cardiovascular/dependence_2_INDFMPIR.html), [dependence_3_diabetes_treatment.html](module_b.cardiovascular/dependence_3_diabetes_treatment.html), [dependence_4_diabetes_duration.html](module_b.cardiovascular/dependence_4_diabetes_duration.html), [dependence_5_RIDRETH3.html](module_b.cardiovascular/dependence_5_RIDRETH3.html)

### `module_b.eye` (primary)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 450 of 450 VALIDATION rows; base value -0.1968; largest additivity gap 6.7e-16. Permutation baseline ROC-AUC 0.637 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Diabetes treatment | 0.4126 | -0.0134 | 0.0631 ± 0.0307 (#1) | 0.810 (#1) | 0.2% |
| 2 | Systolic blood pressure | 0.2887 | +0.0163 | 0.0159 ± 0.0109 (#4) | 0.585 (#2) | 8.0% |
| 3 | Years since diabetes diagnosis | 0.2480 | -0.0102 | 0.0341 ± 0.0119 (#3) | 0.380 (#5) | 0.9% |
| 4 | Diastolic blood pressure | 0.2449 | -0.0224 | 0.0470 ± 0.0132 (#2) | 0.562 (#3) | 8.0% |
| 5 | Sex | 0.1935 | -0.0078 | 0.0155 ± 0.0066 (#5) | 0.194 (#8) | 0.0% |
| 6 | Race/ethnicity | 0.1836 | +0.0301 | 0.0123 ± 0.0054 (#6) | 0.497 (#4) | 0.0% |
| 7 | High blood pressure (measured or treated) | 0.1714 | +0.0029 | 0.0104 ± 0.0078 (#7) | 0.289 (#6) | 2.9% |
| 8 | BMI | 0.1457 | +0.0048 | 0.0021 ± 0.0063 (#11) | 0.207 (#7) | 5.8% |
| 9 | Smoking | 0.1344 | -0.0028 | -0.0039 ± 0.0052 (#15) | 0.184 (#9) | 0.0% |
| 10 | Total cholesterol | 0.0855 | +0.0036 | -0.0029 ± 0.0015 (#14) | 0.158 (#10) | 10.2% |

**Agreement.** SHAP vs permutation: Spearman 0.79 over 15 features, top-5 overlap 5/5. SHAP vs standardised coefficients: Spearman 0.94, top-5 overlap 4/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Smoking: SHAP #9, permutation #15 - its permutation drop is within 2 SD of zero (noisy).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 265 | no | Diabetes treatment (0.412, overall #1), Systolic blood pressure (0.296, overall #2), Diastolic blood pressure (0.273, overall #4), Years since diabetes diagnosis (0.263, overall #3), Sex (0.193, overall #5) |
| Non-Hispanic Black | 122 | yes | Diabetes treatment (0.445, overall #1), Systolic blood pressure (0.317, overall #2), Years since diabetes diagnosis (0.279, overall #3), Diastolic blood pressure (0.261, overall #4), Race/ethnicity (0.207, overall #6) |
| Mexican American | 84 | no | Diabetes treatment (0.360, overall #1), Systolic blood pressure (0.254, overall #2), Years since diabetes diagnosis (0.237, overall #3), Diastolic blood pressure (0.216, overall #4), Sex (0.193, overall #5) |

Figures: [shap_bar.html](module_b.eye/shap_bar.html), [shap_beeswarm.html](module_b.eye/shap_beeswarm.html), [dependence_1_diabetes_treatment.html](module_b.eye/dependence_1_diabetes_treatment.html), [dependence_2_sbp_mean.html](module_b.eye/dependence_2_sbp_mean.html), [dependence_3_diabetes_duration.html](module_b.eye/dependence_3_diabetes_duration.html), [dependence_4_dbp_mean.html](module_b.eye/dependence_4_dbp_mean.html), [dependence_5_RIAGENDR.html](module_b.eye/dependence_5_RIAGENDR.html)

### `module_b.neuropathy` (primary)

LogisticRegression explained with LinearExplainer on the log-odds scale. Background 500 TRAIN rows; SHAP on 176 of 176 VALIDATION rows; base value -0.1136; largest additivity gap 4.4e-16. Permutation baseline ROC-AUC 0.759 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Std. coefficient | Missing |
|---|---|---|---|---|---|---|
| 1 | Age | 0.3859 | +0.0042 | 0.1466 ± 0.0405 (#1) | 0.479 (#2) | 0.0% |
| 2 | Diabetes treatment | 0.3185 | -0.0125 | 0.0484 ± 0.0175 (#2) | 0.685 (#1) | 0.0% |
| 3 | Waist circumference | 0.2865 | -0.0134 | 0.0339 ± 0.0139 (#3) | 0.397 (#3) | 2.8% |
| 4 | Sex | 0.2656 | -0.0158 | 0.0125 ± 0.0263 (#6) | 0.266 (#5) | 0.0% |
| 5 | Race/ethnicity | 0.1385 | +0.0264 | 0.0056 ± 0.0042 (#9) | 0.381 (#4) | 0.0% |
| 6 | Years since diabetes diagnosis | 0.1150 | -0.0241 | 0.0113 ± 0.0082 (#7) | 0.250 (#6) | 1.1% |
| 7 | Family income-to-poverty ratio | 0.1118 | +0.0132 | 0.0065 ± 0.0063 (#8) | 0.160 (#10) | 9.7% |
| 8 | Systolic blood pressure | 0.1089 | +0.0071 | 0.0187 ± 0.0061 (#5) | 0.182 (#9) | 5.1% |
| 9 | Diastolic blood pressure | 0.0978 | -0.0052 | 0.0015 ± 0.0068 (#10) | 0.198 (#8) | 6.8% |
| 10 | BMI | 0.0945 | +0.0096 | 0.0198 ± 0.0069 (#4) | 0.208 (#7) | 3.4% |

**Agreement.** SHAP vs permutation: Spearman 0.69 over 11 features, top-5 overlap 3/5. SHAP vs standardised coefficients: Spearman 0.89, top-5 overlap 5/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- BMI: SHAP #10, permutation #4 - related to Waist circumference (r = 0.87).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age 60+ | 125 | no | Diabetes treatment (0.334, overall #2), Age (0.301, overall #1), Waist circumference (0.273, overall #3), Sex (0.265, overall #4), Race/ethnicity (0.140, overall #5) |
| Non-Hispanic Black | 41 | no | Age (0.374, overall #1), Diabetes treatment (0.320, overall #2), Waist circumference (0.298, overall #3), Sex (0.270, overall #4), Diastolic blood pressure (0.125, overall #9) |
| Mexican American | 55 | no | Age (0.324, overall #1), Diabetes treatment (0.280, overall #2), Sex (0.263, overall #4), Waist circumference (0.238, overall #3), Race/ethnicity (0.204, overall #5) |

Figures: [shap_bar.html](module_b.neuropathy/shap_bar.html), [shap_beeswarm.html](module_b.neuropathy/shap_beeswarm.html), [dependence_1_RIDAGEYR.html](module_b.neuropathy/dependence_1_RIDAGEYR.html), [dependence_2_diabetes_treatment.html](module_b.neuropathy/dependence_2_diabetes_treatment.html), [dependence_3_BMXWAIST.html](module_b.neuropathy/dependence_3_BMXWAIST.html), [dependence_4_RIAGENDR.html](module_b.neuropathy/dependence_4_RIAGENDR.html), [dependence_5_RIDRETH1.html](module_b.neuropathy/dependence_5_RIDRETH1.html)

### `module_c.readmit_30d` (primary)

RandomForestClassifier explained with TreeExplainer on the probability scale. Background 500 TRAIN rows; SHAP on 3,000 of 14,911 VALIDATION rows; base value 0.4285; largest additivity gap 7.0e-09. Permutation baseline ROC-AUC 0.671 (base model, all VALIDATION rows).

| Rank | Feature | Mean abs SHAP | Mean SHAP | Permutation ROC-AUC drop | Missing |
|---|---|---|---|---|---|
| 1 | Discharge destination | 0.0430 | -0.0016 | 0.0439 ± 0.0019 (#1) | 0.0% |
| 2 | Inpatient admissions in prior year | 0.0402 | +0.0043 | 0.0316 ± 0.0015 (#2) | 0.0% |
| 3 | All visits in prior year | 0.0276 | +0.0047 | 0.0084 ± 0.0025 (#3) | 0.0% |
| 4 | Number of diagnoses | 0.0114 | -0.0009 | 0.0013 ± 0.0009 (#9) | 0.0% |
| 5 | Age band | 0.0103 | -0.0021 | 0.0021 ± 0.0007 (#7) | 0.0% |
| 6 | Diabetes medication prescribed | 0.0081 | +0.0004 | 0.0007 ± 0.0011 (#15) | 0.0% |
| 7 | Length of stay | 0.0080 | +0.0006 | 0.0033 ± 0.0008 (#4) | 0.0% |
| 8 | Payer | 0.0065 | +0.0012 | 0.0022 ± 0.0011 (#6) | 39.7% |
| 9 | Primary diagnosis group | 0.0065 | +0.0012 | 0.0027 ± 0.0005 (#5) | 0.0% |
| 10 | Lab tests during stay | 0.0063 | -0.0008 | 0.0006 ± 0.0007 (#16) | 0.0% |

**Agreement.** SHAP vs permutation: Spearman 0.86 over 30 features, top-5 overlap 3/5.

**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):

- Number of diagnoses: SHAP #4, permutation #9 - its permutation drop is within 2 SD of zero (noisy).
- Diabetes medication prescribed: SHAP #6, permutation #15 - related to Diabetes medications used (derived); its permutation drop is within 2 SD of zero (noisy).
- Lab tests during stay: SHAP #10, permutation #16 - its permutation drop is within 2 SD of zero (noisy).

**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; 'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.

| Subgroup | n | Phase 07 flag | Top features (mean abs SHAP, overall rank) |
|---|---|---|---|
| Age [90-100) | 84 | yes | Discharge destination (0.041, overall #1), Inpatient admissions in prior year (0.037, overall #2), All visits in prior year (0.027, overall #3), Diabetes medication prescribed (0.011, overall #6), Number of diagnoses (0.008, overall #4) |

Figures: [shap_bar.html](module_c.readmit_30d/shap_bar.html), [shap_beeswarm.html](module_c.readmit_30d/shap_beeswarm.html), [dependence_1_discharge_disposition.html](module_c.readmit_30d/dependence_1_discharge_disposition.html), [dependence_2_number_inpatient.html](module_c.readmit_30d/dependence_2_number_inpatient.html), [dependence_3_total_prior_visits.html](module_c.readmit_30d/dependence_3_total_prior_visits.html), [dependence_4_number_diagnoses.html](module_c.readmit_30d/dependence_4_number_diagnoses.html), [dependence_5_age_ordinal.html](module_c.readmit_30d/dependence_5_age_ordinal.html)

### `module_b.cardiovascular_survival` (exploratory, no SHAP)

Cox model trained on 110 cardiovascular deaths; hazard ratio per SD of the predictor (standardised inputs), from training. Exploratory: not used for any claim, and hazard ratios here are associations adjusted for the other predictors only.

| Predictor | Coefficient | Hazard ratio per SD | p |
|---|---|---|---|
| Age | 0.688 | 1.99 | 0.000 |
| Male sex | 0.141 | 1.15 | 0.128 |
| History of cardiovascular disease | 0.467 | 1.60 | 0.000 |
| HbA1c | -0.076 | 0.93 | 0.481 |
| Years since diabetes diagnosis | 0.033 | 1.03 | 0.693 |
| Systolic blood pressure | 0.022 | 1.02 | 0.802 |
| Total cholesterol | 0.211 | 1.23 | 0.015 |
| HDL cholesterol | -0.072 | 0.93 | 0.453 |
| Current smoking | 0.122 | 1.13 | 0.178 |
| Treated with insulin | 0.047 | 1.05 | 0.609 |

## Patient-level examples (VALIDATION)

One higher and one lower estimate per model: the VALIDATION rows nearest the 95th and 5th percentiles of the calibrated probability. Contributions are on the explained scale of each model (see Method). The same block is returned by the predictors with `explain=True` (schema: documentation/api/explanation_schema.md).

Patient-facing items group correlated features (blood pressure, body size, alcohol use, prior hospital use) and leave out values that were not provided. **Share** is the item's |contribution| as a percentage of all display-level |contributions| and, with the direction, is what a UI shows. The contribution column is for research readers only.

### Examples: `module_a.elevated_risk`

**High estimate** (VALIDATION row 69, near the 95th percentile; calibrated probability 0.699, base value -0.2680 -> model output 1.8629):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Age | 63 years | 26.9% | +0.7917 |
| higher | Race/ethnicity | non-Hispanic Black race/ethnicity | 21.3% | +0.6277 |
| higher | Body size | BMI 37.6 kg/m², waist 106 cm, waist-to-height ratio 0.64, height 165 cm, weight 102 kg | 14.7% | +0.4342 |
| lower | Smoking | never smoking | 2.2% | -0.0657 |
| lower | Education | some college education | 1.9% | -0.0574 |
| lower | Told of high cholesterol | no | 1.7% | -0.0495 |

Not provided (left out of the list and text): Systolic blood pressure, Diastolic blood pressure; 8.0% of all contributions, net -0.1059.

> Compared with the average profile in the model's training data, age of 63 years, non-Hispanic Black race/ethnicity and body size (BMI 37.6 kg/m², waist 106 cm, waist-to-height ratio 0.64, height 165 cm, weight 102 kg) were most associated with a higher estimated risk of an HbA1c of 5.7% or higher. Never smoking, some college education and never told of high cholesterol were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 2, near the 5th percentile; calibrated probability 0.031, base value -0.2680 -> model output -2.3885):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Sedentary time | 300 min/day | 1.5% | +0.0320 |
| higher | Serum creatinine | 0.65 mg/dL | 0.5% | +0.0109 |
| lower | Age | 34 years | 28.9% | -0.6377 |
| lower | Race/ethnicity | non-Hispanic White race/ethnicity | 21.4% | -0.4717 |
| lower | Body size | BMI 23.3 kg/m², waist 89 cm, waist-to-height ratio 0.52, height 172 cm, weight 69 kg | 16.3% | -0.3595 |

> Compared with the average profile in the model's training data, sedentary time of 300 min/day and serum creatinine of 0.65 mg/dL were most associated with a higher estimated risk of an HbA1c of 5.7% or higher. Age of 34 years, non-Hispanic White race/ethnicity and body size (BMI 23.3 kg/m², waist 89 cm, waist-to-height ratio 0.52, height 172 cm, weight 69 kg) were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_a.undiagnosed_diabetes`

**High estimate** (VALIDATION row 4, near the 95th percentile; calibrated probability 0.109, base value -1.0800 -> model output 2.0097):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Age | 70 years | 10.2% | +1.2793 |
| higher | Race/ethnicity | non-Hispanic Black race/ethnicity | 5.4% | +0.6777 |
| higher | HDL cholesterol | 35 mg/dL | 4.6% | +0.5807 |
| lower | Non-HDL cholesterol | 83 mg/dL | 2.4% | -0.3029 |
| lower | Age group | age group 60+ | 1.3% | -0.1683 |
| lower | Smoking | former smoking | 1.3% | -0.1670 |

Not provided (left out of the list and text): BMI, Height, Weight, Waist-to-height ratio, Waist circumference, BMI category; 67.9% of all contributions, net +0.7252.

> Compared with the average profile in the model's training data, age of 70 years, non-Hispanic Black race/ethnicity and HDL cholesterol of 35 mg/dL were most associated with a higher estimated risk of an HbA1c of 6.5% or higher. Non-HDL cholesterol of 83 mg/dL, age group 60+ and former smoking were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 2, near the 5th percentile; calibrated probability 0.000, base value -1.0800 -> model output -3.7985):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Uric acid | 3.6 mg/dL | 3.3% | +0.1112 |
| higher | Serum creatinine | 0.65 mg/dL | 3.0% | +0.1033 |
| higher | Sedentary time | 300 min/day | 1.6% | +0.0550 |
| lower | Age | 34 years | 21.2% | -0.7177 |
| lower | Race/ethnicity | non-Hispanic White race/ethnicity | 20.8% | -0.7047 |
| lower | Body size | BMI 23.3 kg/m², waist 89 cm, waist-to-height ratio 0.52, height 172 cm, weight 69 kg | 16.3% | -0.5530 |

> Compared with the average profile in the model's training data, uric acid of 3.6 mg/dL, serum creatinine of 0.65 mg/dL and sedentary time of 300 min/day were most associated with a higher estimated risk of an HbA1c of 6.5% or higher. Age of 34 years, non-Hispanic White race/ethnicity and body size (BMI 23.3 kg/m², waist 89 cm, waist-to-height ratio 0.52, height 172 cm, weight 69 kg) were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_b.kidney_reduced`

**High estimate** (VALIDATION row 378, near the 95th percentile; calibrated probability 0.764, base value -0.0971 -> model output 1.4173):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Age | 80 years | 42.3% | +0.6704 |
| higher | Body size | BMI 34.9 kg/m², waist 127 cm | 12.1% | +0.1912 |
| higher | Blood pressure | systolic 132 mmHg, diastolic 60 mmHg, high blood pressure, measured or treated: yes | 10.0% | +0.1591 |
| lower | Total cholesterol | 127 mg/dL | 2.0% | -0.0313 |
| lower | Sex | male sex | 0.2% | -0.0036 |

> Compared with the average profile in the model's training data, age of 80 years, body size (BMI 34.9 kg/m², waist 127 cm) and blood pressure (systolic 132 mmHg, diastolic 60 mmHg, high blood pressure, measured or treated: yes) were most associated with a higher estimated risk of a kidney disease indicator (ACR >= 30 mg/g or eGFR < 60). Total cholesterol of 127 mg/dL and male sex were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 229, near the 5th percentile; calibrated probability 0.107, base value -0.0971 -> model output -1.7489):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Smoking | former smoking | 3.3% | +0.0590 |
| lower | Blood pressure | systolic 117 mmHg, diastolic 75 mmHg, high blood pressure, measured or treated: no | 41.0% | -0.7248 |
| lower | Years since diabetes diagnosis | 1 year | 14.0% | -0.2481 |
| lower | Age | 56 years | 8.8% | -0.1554 |

> Compared with the average profile in the model's training data, former smoking was most associated with a higher estimated risk of a kidney disease indicator (ACR >= 30 mg/g or eGFR < 60). Blood pressure (systolic 117 mmHg, diastolic 75 mmHg, high blood pressure, measured or treated: no), diabetes diagnosed 1 year ago and age of 56 years were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_b.kidney`

**High estimate** (VALIDATION row 25, near the 95th percentile; calibrated probability 0.938, base value -0.0054 -> model output 2.7056):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Blood pressure | systolic 158 mmHg, diastolic 63 mmHg, high blood pressure, measured or treated: yes | 13.9% | +0.5706 |
| higher | Age | 80 years | 10.7% | +0.4412 |
| higher | Race/ethnicity | non-Hispanic White race/ethnicity | 2.2% | +0.0889 |
| lower | HbA1c | 6.1% | 6.5% | -0.2672 |
| lower | Years since diabetes diagnosis | 0 years | 5.3% | -0.2169 |
| lower | Smoking | never smoking | 2.4% | -0.0971 |

Not provided (left out of the list and text): Uric acid, Blood urea nitrogen (BUN); 53.4% of all contributions, net +2.1947.

> Compared with the average profile in the model's training data, blood pressure (systolic 158 mmHg, diastolic 63 mmHg, high blood pressure, measured or treated: yes), age of 80 years and non-Hispanic White race/ethnicity were most associated with a higher estimated risk of a kidney disease indicator (ACR >= 30 mg/g or eGFR < 60). HbA1c of 6.1%, diabetes diagnosed 0 years ago and never smoking were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 54, near the 5th percentile; calibrated probability 0.074, base value -0.0054 -> model output -2.0046):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Uric acid | 8.2 mg/dL | 15.3% | +0.5554 |
| higher | Diabetes treatment | treatment with insulin only | 5.8% | +0.2107 |
| higher | Smoking | former smoking | 1.4% | +0.0500 |
| lower | Blood pressure | systolic 95 mmHg, diastolic 65 mmHg, high blood pressure, measured or treated: no | 27.3% | -0.9928 |
| lower | Blood urea nitrogen (BUN) | 11 mg/dL | 15.6% | -0.5656 |
| lower | Age | 39 years | 13.4% | -0.4872 |

> Compared with the average profile in the model's training data, uric acid of 8.2 mg/dL, treatment with insulin only and former smoking were most associated with a higher estimated risk of a kidney disease indicator (ACR >= 30 mg/g or eGFR < 60). Blood pressure (systolic 95 mmHg, diastolic 65 mmHg, high blood pressure, measured or treated: no), blood urea nitrogen of 11 mg/dL and age of 39 years were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_b.cardiovascular`

**High estimate** (VALIDATION row 73, near the 95th percentile; calibrated probability 0.605, base value -0.1821 -> model output 1.3447):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Age | 80 years | 33.2% | +0.7574 |
| higher | Diabetes treatment | treatment with insulin only | 14.7% | +0.3370 |
| higher | HDL cholesterol | 33 mg/dL | 8.9% | +0.2024 |
| lower | Race/ethnicity | Mexican American race/ethnicity | 13.4% | -0.3057 |
| lower | Body size | waist 102 cm | 2.2% | -0.0507 |
| lower | Sex | female sex | 1.0% | -0.0225 |

Not provided (left out of the list and text): BMI; 6.9% of all contributions, net +0.1582.

> Compared with the average profile in the model's training data, age of 80 years, treatment with insulin only and HDL cholesterol of 33 mg/dL were most associated with a higher estimated risk of reported cardiovascular disease. Mexican American race/ethnicity, body size (waist 102 cm) and female sex were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 148, near the 5th percentile; calibrated probability 0.065, base value -0.1821 -> model output -1.7102):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Body size | BMI 45.5 kg/m² | 7.7% | +0.2125 |
| higher | Family income-to-poverty ratio | 1.94 | 1.5% | +0.0412 |
| higher | HbA1c | 6.5% | 1.4% | +0.0388 |
| lower | Age | 39 years | 32.6% | -0.8945 |
| lower | Blood pressure | systolic 110 mmHg, diastolic 65 mmHg, high blood pressure, measured or treated: no | 11.6% | -0.3195 |
| lower | Race/ethnicity | Mexican American race/ethnicity | 11.1% | -0.3057 |

Not provided (left out of the list and text): Waist circumference; 11.5% of all contributions, net +0.3147.

> Compared with the average profile in the model's training data, body size (BMI 45.5 kg/m²), family income-to-poverty ratio of 1.94 and HbA1c of 6.5% were most associated with a higher estimated risk of reported cardiovascular disease. Age of 39 years, blood pressure (systolic 110 mmHg, diastolic 65 mmHg, high blood pressure, measured or treated: no) and Mexican American race/ethnicity were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_b.eye`

**High estimate** (VALIDATION row 133, near the 95th percentile; calibrated probability 0.448, base value -0.1968 -> model output 1.3594):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Diabetes treatment | treatment with insulin only | 35.1% | +0.9774 |
| higher | Years since diabetes diagnosis | 29 years | 19.0% | +0.5291 |
| higher | Blood pressure | systolic 125 mmHg, diastolic 55 mmHg, high blood pressure, measured or treated: yes | 7.9% | +0.2194 |
| lower | Race/ethnicity | non-Hispanic Black race/ethnicity | 7.5% | -0.2075 |
| lower | Family income-to-poverty ratio | 5.00 | 6.8% | -0.1888 |
| lower | Total cholesterol | 90 mg/dL | 5.2% | -0.1440 |

> Compared with the average profile in the model's training data, treatment with insulin only, diabetes diagnosed 29 years ago and blood pressure (systolic 125 mmHg, diastolic 55 mmHg, high blood pressure, measured or treated: yes) were most associated with a higher estimated risk of reported retinopathy. Non-Hispanic Black race/ethnicity, family income-to-poverty ratio of 5.00 and total cholesterol of 90 mg/dL were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 121, near the 5th percentile; calibrated probability 0.094, base value -0.1968 -> model output -1.3027):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Sex | male sex | 10.9% | +0.1865 |
| higher | Total cholesterol | 190 mg/dL | 2.8% | +0.0473 |
| higher | HDL cholesterol | 45 mg/dL | 1.7% | +0.0291 |
| lower | Blood pressure | systolic 125 mmHg, diastolic 69 mmHg, high blood pressure, measured or treated: no | 24.1% | -0.4126 |
| lower | Diabetes treatment | treatment with diabetes pills only | 16.7% | -0.2857 |
| lower | Years since diabetes diagnosis | 4 years | 14.2% | -0.2441 |

> Compared with the average profile in the model's training data, male sex, total cholesterol of 190 mg/dL and HDL cholesterol of 45 mg/dL were most associated with a higher estimated risk of reported retinopathy. Blood pressure (systolic 125 mmHg, diastolic 69 mmHg, high blood pressure, measured or treated: no), treatment with diabetes pills only and diabetes diagnosed 4 years ago were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_b.neuropathy`

**High estimate** (VALIDATION row 155, near the 95th percentile; calibrated probability 0.549, base value -0.1136 -> model output 1.3751):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Age | 85 years | 36.8% | +0.8631 |
| higher | Diabetes treatment | treatment with insulin and diabetes pills | 21.3% | +0.4992 |
| higher | Sex | male sex | 10.8% | +0.2527 |
| lower | Race/ethnicity | non-Hispanic White race/ethnicity | 3.2% | -0.0754 |
| lower | Years since diabetes diagnosis | 10 years | 2.4% | -0.0555 |
| lower | Body size | BMI 31.8 kg/m² | 1.0% | -0.0244 |

Not provided (left out of the list and text): Waist circumference; 11.6% of all contributions, net -0.2732.

> Compared with the average profile in the model's training data, age of 85 years, treatment with insulin and diabetes pills and male sex were most associated with a higher estimated risk of reduced foot sensation on the monofilament test. Non-Hispanic White race/ethnicity, diabetes diagnosed 10 years ago and body size (BMI 31.8 kg/m²) were most associated with a lower estimated risk. Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 165, near the 5th percentile; calibrated probability 0.151, base value -0.1136 -> model output -1.3761):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Race/ethnicity | Mexican American race/ethnicity | 12.2% | +0.2045 |
| lower | Body size | BMI 32.4 kg/m², waist 92 cm | 24.0% | -0.4010 |
| lower | Sex | female sex | 16.6% | -0.2782 |
| lower | Family income-to-poverty ratio | 4.54 | 12.9% | -0.2164 |

> Compared with the average profile in the model's training data, Mexican American race/ethnicity was most associated with a higher estimated risk of reduced foot sensation on the monofilament test. Body size (BMI 32.4 kg/m², waist 92 cm), female sex and family income-to-poverty ratio of 4.54 were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

### Examples: `module_c.readmit_30d`

**High estimate** (VALIDATION row 5010, near the 95th percentile; calibrated probability 0.248, base value 0.4285 -> model output 0.6655):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Prior hospital use | inpatient 4 admissions, emergency 1 visit, outpatient 1 visit, total 6 visits | 76.8% | +0.3039 |
| higher | Age band | age 70-79 | 1.2% | +0.0049 |
| higher | Metformin at discharge | no metformin | 0.8% | +0.0030 |
| lower | Discharge destination | Discharged to home | 4.0% | -0.0158 |
| lower | Diabetes medication prescribed | no diabetes medication prescribed | 2.7% | -0.0105 |
| lower | Length of stay | 1 day | 2.6% | -0.0104 |

> Compared with the average profile in the model's training data, prior hospital use (inpatient 4 admissions, emergency 1 visit, outpatient 1 visit, total 6 visits), age 70-79 and no metformin were most associated with a higher estimated risk of readmission within 30 days. Discharge destination "Discharged to home", no diabetes medication prescribed and length of stay of 1 day were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

**Low estimate** (VALIDATION row 10416, near the 5th percentile; calibrated probability 0.040, base value 0.4285 -> model output 0.2468):

| Direction | Feature or group | Value | Share | Contribution |
|---|---|---|---|---|
| higher | Procedures during stay | 0 procedures | 1.6% | +0.0033 |
| higher | Lab tests during stay | 54 tests | 1.5% | +0.0033 |
| higher | Metformin at discharge | no metformin | 1.1% | +0.0024 |
| lower | Prior hospital use | inpatient 0 admissions, emergency 0 visits, outpatient 0 visits, total 0 visits | 28.4% | -0.0613 |
| lower | Discharge destination | Discharged to home | 21.2% | -0.0456 |
| lower | Age band | age 50-59 | 9.0% | -0.0195 |

Not provided (left out of the list and text): Admitting specialty; 3.0% of all contributions, net +0.0064.

> Compared with the average profile in the model's training data, 0 procedures during the stay, 54 tests during the stay and no metformin were most associated with a higher estimated risk of readmission within 30 days. Prior hospital use (inpatient 0 admissions, emergency 0 visits, outpatient 0 visits, total 0 visits), discharge destination "Discharged to home" and age 50-59 were most associated with a lower estimated risk. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.

## Latency with explanations

Machine: Windows 10, Intel64 Family 6 Model 141 Stepping 1, GenuineIntel, 12 logical CPUs, Python 3.11.9. Median of 3 runs, model loading excluded, explanation workers: 8.

| Predictor | Explained model(s) | Rows | Seconds, explain off | Seconds, explain on | ms per row, on |
|---|---|---|---|---|---|
| Module A | elevated_risk + undiagnosed_diabetes | 1 | 0.025 | 0.051 | 50.5 |
| Module A | elevated_risk + undiagnosed_diabetes | 1,000 | 0.069 | 1.037 | 1.0 |
| Module B | kidney + cardiovascular + eye + neuropathy | 1 | 0.045 | 0.090 | 90.0 |
| Module B | kidney + cardiovascular + eye + neuropathy | 1,000 | 0.112 | 1.363 | 1.4 |
| Module C | readmit_30d | 1 | 0.030 | 0.210 | 209.9 |
| Module C | readmit_30d | 1,000 | 0.122 | 29.735 | 29.7 |

## Limitations

- SHAP explains each model, not the biology: a feature can rank high as a proxy (e.g. payer or race for access to care, or a missing laboratory value for who was tested).
- Missing values contribute through the imputed value and its missing indicator; a large contribution from 'not provided' describes the training data's missingness pattern, not the person.
- Contributions are relative to the TRAIN background average; a different reference population would give different numbers.
- Interventional SHAP treats features as independent when replacing values with background values, which can create unrealistic combinations for correlated features.
- Module C global summaries use a fixed seeded subsample of VALIDATION for SHAP (see configs/xai.yaml); permutation importance uses every VALIDATION row.
- Explanations are not validated with users; the plain-language text is a research draft.

**Research prototype - not for clinical diagnosis.**
