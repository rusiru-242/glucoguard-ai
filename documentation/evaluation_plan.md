# Phase 07 test evaluation plan (pre-registered)

> Research prototype, not a clinical diagnosis tool. This plan describes how held-out test data
> will be used to describe the models. It makes no clinical claim.

**Status.** Written and committed on 2026-12-05, **before any test split was loaded**. The
machine-readable version is [configs/evaluation_plan.yaml](../configs/evaluation_plan.yaml).
`scripts/evaluate_all.py` records that file's sha256 in `reports/evaluation/TEST_RUN.json`.

## Ground rules

1. **The test sets are opened once.** The first successful run writes `TEST_RUN.json` with:
   - the timestamp and git commit;
   - the plan hash;
   - the sha256 of every test split and model file.

   A second run is refused unless `--rerun-reason "<text>"` is given. The reason is appended to
   `TEST_RUN.json` and to the Decisions log in CLAUDE.md.
2. **Results are final.** After the test results are seen, nothing is retuned, no threshold
   changes and no model is switched.
3. **The selected models are not retrained.** The saved `model.joblib` must match the sha256 in
   its metadata. Thresholds are the stored ones, chosen on validation.
4. **Validation is reproduced first.** Validation predictions are recomputed from the saved
   models. They must reproduce the stored validation ROC-AUC within 1e-6, otherwise the run
   stops.
5. **The other candidates are shown for transparency only.**
   - Each non-selected candidate is refitted on TRAIN from its stored best hyperparameters,
     the same deterministic refit the tuning search performed.
   - If a refit does not reproduce its stored validation ROC-AUC within 0.001, it is still
     reported, marked "not reproduced".
6. **Numbers only from code.** The report, model cards and dashboard JSON are written by the
   evaluation code.

## Primary claims

Each primary claim is the selected model, at its validation-chosen threshold, on the test set.

| Module | Model | Selected | Notes |
|---|---|---|---|
| A | `elevated_risk` | logistic regression (isotonic) | primary metric ROC-AUC |
| A | `undiagnosed_diabetes` | logistic regression (isotonic) | primary metric PR-AUC; sets the `recommend_lab_test` prompt, not a diabetes prediction |
| B | `kidney_reduced` (no BUN / uric acid) | logistic regression | **primary kidney result** |
| B | `kidney` (full) | logistic regression | secondary kidney result |
| B | `cardiovascular` (`cvd_any`) | logistic regression | |
| B | `eye` (`retinopathy`) | logistic regression | weak signal on validation (0.637); described as such |
| B | `neuropathy` | logistic regression | 1999-2004 data, stratified test split |
| C | `readmit_30d` | random forest (sigmoid) | both operating points (primary 0.0806, capacity 0.1604) and the three presentation tiers |

**Secondary (transparency only).** All other candidates from each module are scored on test.
They are uncalibrated, as they were when compared on validation.

## Metrics

- **Discrimination.** ROC-AUC and PR-AUC, each with a 1,000-draw percentile bootstrap 95% CI.
  - Modules A and B resample participants.
  - Module C resamples **patients** (`patient_nbr`), keeping each patient's encounters together.
- **Overall accuracy of probabilities.** Brier score.
- **Calibration.** Probabilities are clipped to [1e-6, 1 - 1e-6] before the logit.
  - In-the-large: observed prevalence minus mean predicted risk, and the observed/expected ratio.
  - Slope: the coefficient of logit(p) in a logistic regression of y on logit(p).
  - Intercept: from the same model with logit(p) as an offset.
  - Curve: 10 equal-width bins. A bin's error counts only when the bin has n ≥ 50.
- **At the stored threshold(s).**
  - Sensitivity, specificity, PPV, NPV, F1 and accuracy.
  - The share flagged and the confusion matrix.
  - Module C also reports lift (PPV divided by prevalence).
- **Decision curves.** Net benefit for thresholds 0.05 to 0.50 in steps of 0.01, compared with
  treating everyone and treating no one.

## Validation vs test

- **Metrics compared.** ROC-AUC, PR-AUC, Brier, sensitivity, specificity and PPV.
- **Drop.** Validation minus test, for each metric.
- **CI of the drop.** The validation and test sets are each bootstrapped independently, 1,000
  times.
- **Flag.** A ROC-AUC drop above **0.05** (point estimate) is flagged.

## Paired comparison with the best alternative

- **Best alternative.** The non-selected candidate with the highest CV mean primary metric on
  TRAIN. This was fixed before testing.
- **What is compared.** Selected model minus best alternative, in ROC-AUC and PR-AUC.
  - Both use uncalibrated probabilities, on the same bootstrap resamples (paired).
- **Use.** Reported only. It is **never** used to switch models.

## Subgroups

- **Variables.**
  - Modules A and B: sex, age group and race/ethnicity. Module A adds `bp_method`.
  - Module C: age band, gender, race and admission type.
- **Reported for every group.** n, positives, prevalence, ROC-AUC, PR-AUC, mean predicted vs
  observed, and sensitivity and PPV at the threshold.
- **Flag.** A group is flagged only if its ROC-AUC is **more than 0.05 below the model's overall
  test ROC-AUC and** it has **≥ 30 positives**. Smaller groups are shown but never flagged.
- **Mexican American (Module A).** Always shown explicitly, flagged or not.

## Calibration problem flags

These are reported and never acted on. A model is flagged when any of the following holds:

- the observed/expected ratio is outside [0.8, 1.25];
- the slope is outside [0.8, 1.2];
- any bin with n ≥ 50 is more than 0.05 from its observed rate.

## Module A extras

- **Survey weights.** Metrics are also weighted by WTMEC2YR: ROC-AUC, PR-AUC, Brier, and
  threshold metrics including the share flagged.
  - These are point estimates only. Design-based CIs (strata/PSU) are not computed.
- **FPG sensitivity labels.** Both models are scored against `elevated_risk_fpg` and
  `undiagnosed_diabetes_fpg`. These labels exist only in the fasting subsample.
- **HbA1c instrument period.** It cannot be identified from the stored columns, and the test set
  is a single cycle. For context only, the HbA1c distribution is compared between validation and
  test: the mean and the shares ≥ 5.7% and ≥ 6.5%.
- **bp_method.**
  - SBP/DBP distributions by method, TRAIN vs TEST.
  - Test performance by method.
- **Validation limitations re-checked on test.**
  - The Mexican American gap.
  - The worst calibration bin.
  - The age-80 top-code.
  - The BP-method shift.
  - The share with `insufficient_data`.
- **Pima check: a limited sanity check, not an external validation.**
  - **Model.** A logistic regression on the only features Pima shares with NHANES: age, BMI and
    diastolic BP.
  - **Training.** On TRAIN only, with Module A's logistic-regression preprocessing, C grid and
    CV. There is one model per NHANES label (`elevated_risk`, `undiagnosed_diabetes`).
  - **Evaluated on.** The NHANES test cycle, its women only, and Pima (`Outcome`, OGTT
    diabetes). Pima uses complete cases, and n is reported.
  - **Metrics.** Discrimination only. Calibration is not comparable because the label,
    population and prevalence all differ.

## Module B extras

- **bp_method shift.**
  - **Why.** BP was measured by auscultation in 2011-2016. The 2017-2018 test cycle is
    oscillometric.
  - **Distributions.** For the kidney, cardiovascular and eye datasets, TRAIN vs TEST
    distributions of `sbp_mean`, `dbp_mean` and `hypertension` are compared (mean, SD,
    quartiles).
  - **No-BP variants.** Two variants are pre-registered in
    [configs/module_b.yaml](../configs/module_b.yaml): `kidney_reduced_no_bp` and
    `cardiovascular_no_bp`.
    - **Features.** The parent's features minus `sbp_mean`, `dbp_mean` and `hypertension`
      (`hypertension` is partly derived from measured BP), plus `told_high_bp` and `on_bp_meds`,
      which come from the questionnaire only.
    - **Training.** The same candidates and the same tuning, selection, calibration and
      threshold rules. They are trained on TRAIN with thresholds chosen on VALIDATION, and
      saved **before** the test run.
    - **Reporting.** They are reported beside the selected models, with a paired test
      difference (selected minus no-BP) on calibrated probabilities. This is reported only and
      never used to switch models.
- **Exploratory survival.**
  - The CV-mortality Cox model gets a test C-index with a bootstrap CI and the event count (13).
  - The 60-month calibration is not evaluated, because the 2017-2018 follow-up is shorter than
    60 months.
  - It is not used for any claim.

## Module C extras

- **Operating points.**
  - Primary (0.0806) and capacity (0.1604) thresholds are applied unchanged.
  - The share flagged at the capacity threshold on test is reported. It need not be 20%.
- **Tiers.** For each of the three tiers (Lower / Average / High risk): n, share, readmitted,
  observed rate, and PPV at or above the tier.
- **Lift.** At both operating points.

## Outputs

- `reports/evaluation/final_evaluation_report.md`.
- `reports/evaluation/model_cards/<model>.md`, for every selected model.
- `reports/evaluation/dashboard/*.json`, with the schema in
  `documentation/evaluation_dashboard_schema.md`.
- `reports/evaluation/figures/` (Plotly HTML + PNG).
- `reports/evaluation/TEST_RUN.json`.

## Deviations from the pre-registered plan

Recorded on 2026-12-06, after the single test run (run 1). No model, threshold or plan item
was changed, and nothing was re-run. The numbers below come from
`reports/evaluation/test_results.json` and the split manifest `datasets/complications/SPLITS.json`.
The generated report lists the same items in its "Deviations" section.

- **Survival scored on 12 cardiovascular deaths, not 13.**
  - The plan stated the event count (13) from the test manifest, which has 832 rows.
  - Two of those rows had zero or missing follow-up and were removed by the cleaning rule the
    model was trained with. One of the two was a death.
  - The C-index therefore uses 830 rows and 12 deaths. The model stays exploratory.
- **HbA1c instrument period not identifiable.**
  - The HbA1c instrument changed during the 2021-2023 cycle (Tosoh G8 to Bio-Rad D-100).
  - No stored column records which instrument measured a sample, so results by instrument
    period could not be produced.
  - Instead, the HbA1c distribution (mean, share >= 5.7%, share >= 6.5%) was compared between
    validation and test, as context only. This was already noted in the plan before the run.
- **No 5-year survival calibration.**
  - Follow-up of the 2017-2018 test cycle ends on 2019-12-31 (median 24 months), which is
    shorter than the 60-month horizon.
  - Calibration at 60 months was therefore not evaluated. This was already noted in the plan
    before the run.
