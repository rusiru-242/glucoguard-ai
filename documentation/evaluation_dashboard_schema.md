# Evaluation dashboard JSON (schema 1.0)

> Research prototype, not for clinical diagnosis. These files hold held-out **test** results
> written once by `scripts/evaluate_all.py` (Phase 07). The Phase 10 model-comparison
> dashboard reads them. Numbers are copied from the evaluation results and are never recomputed.

**Location:** `reports/evaluation/dashboard/`
- `index.json`: lists every model, plus the extras.
- `<model id>.json`: one file per model, e.g. `module_c.readmit_30d.json`.

**Conventions:**
- Probabilities and rates are fractions (0-1), not percentages.
- Missing or undefined values are `null`. The writer never emits `NaN`.
- A **CI object** is `{"estimate", "low", "high"}`, a percentile 95% bootstrap interval
  (1,000 draws; Module C resamples patients).

## `index.json`

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `disclaimer` | string | research-prototype notice; show it in the UI |
| `run` | object | the lock run (see below) |
| `models[]` | array | one entry per model (fields below) |
| `extras.survival_exploratory` | object | exploratory Cox C-index; never present it as a claim |
| `extras.pima_check` | object | limited Pima sanity check (discrimination only) |

The `run` object holds:
- `run`, `status`, `started_at`, `completed_at`;
- `git_commit`, `git_dirty`, `plan`, `plan_sha256`;
- `test_splits` and `models`: maps from path to sha256;
- `rerun_reason`.

Each `models[]` entry has:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `module_<a\|b\|c>.<name>` |
| `file` | string | per-model file name |
| `module` | string | `A`, `B` or `C` |
| `role` | string or null | e.g. `primary_kidney`, `secondary_kidney`, `no_bp_variant` |
| `label`, `selected_model` | string | target and model type |
| `test_roc_auc`, `test_pr_auc` | CI object | test discrimination |
| `roc_auc_drop_flagged` | bool | validation-to-test ROC-AUC drop > 0.05 |
| `calibration_flags` | string[] | pre-registered calibration flags (empty = none) |
| `flagged_subgroups` | string[] | `variable=group`, flagged by the pre-registered rule |

## `<model id>.json`

| Field | Type | Meaning |
|---|---|---|
| `schema_version`, `disclaimer`, `split` (`"test"`), `plan_sha256` | | provenance |
| `id`, `module`, `name`, `label`, `role`, `selected_model`, `calibration_method`, `version` | string | identity |
| `thresholds` | `{name: number}` | stored validation thresholds: `primary` (all models) and `capacity` (Module C) |
| `summary` | object | see below |
| `calibration` | object | see below |
| `operating_points` | `{name: object}` | see below |
| `confusion_matrices` | `{name: {tp, fp, tn, fn}}` | counts per operating point |
| `curves` | object | see below |
| `val_vs_test` | object | see below |
| `subgroups[]` | array | see below |
| `flagged_subgroups` | string[] | as in `index.json` |
| `candidates[]` | array | see below |
| `tiers` | object or null | Module C only, see below |

### `summary`

- `n`, `positives`, `prevalence`.
- `patients`: Module C only; `null` elsewhere.
- `roc_auc` and `pr_auc`: CI objects.
- `brier`.

### `calibration`

- `observed`, `expected`.
- `in_the_large`: observed minus expected.
- `observed_expected_ratio`.
- `intercept`, `slope`.
- `max_bin_error`: computed over bins with n ≥ 50.
- `flags`.

### `operating_points`

Each operating point has:
- `threshold`;
- `sensitivity`, `specificity`, `ppv`, `npv`, `f1`, `accuracy`, `flagged_share`;
- `lift`: Module C only;
- `ci`: CI objects for `sensitivity`, `specificity`, `ppv` and `npv`.

### `curves`

| Curve | Content |
|---|---|
| `roc` | `{fpr[], tpr[]}`, at most 200 points |
| `pr` | `{recall[], precision[], prevalence}`, at most 200 points |
| `calibration` | `[{bin_low, bin_high, n, mean_predicted, observed}]`, 10 equal-width bins; empty bins are omitted |
| `decision_curve` | `[{threshold, model, treat_all, treat_none}]`, thresholds 0.05-0.50 in steps of 0.01 |

### `val_vs_test`

- `threshold`: the primary threshold.
- `metrics`: for each of `roc_auc`, `pr_auc`, `brier`, `sensitivity`, `specificity` and `ppv`,
  an object `{validation, test, drop, low, high}`. Here `drop` = validation minus test, and
  `low` and `high` give its 95% CI.
- `roc_auc_drop_flagged`, `flag_limit`.

### `subgroups[]`

Each entry has:
- `variable`, `group`, `n`, `positives`, `prevalence`;
- `roc_auc`, `pr_auc`;
- `mean_predicted`, `observed`;
- `sensitivity`, `ppv`;
- `gap_to_overall`, `below_gap`;
- `flagged`: true only if the gap is > 0.05 **and** the group has ≥ 30 positives;
- `too_few_positives`.

### `candidates[]`

These are secondary, for transparency only. Probabilities are uncalibrated. Each entry has:
- `model`, `selected`;
- `cv_mean_primary_train`;
- `validation_roc_auc`, `validation_reproduced`;
- `test_roc_auc` and `test_pr_auc`: CI objects;
- `test_brier`.

### `tiers` (Module C only)

- `names`: `{lower, average, high}` mapped to display names.
- `validation[]` and `test[]`: one entry per tier with `{tier, name, from, below, n, share,
  positives, observed_rate, ppv_at_or_above}`.

## Not in the dashboard files

`reports/evaluation/test_results.json` holds the full results. It adds the following:
- FP/FN profiles;
- the Module A extras: survey-weighted metrics, FPG labels, HbA1c context, BP method, Pima;
- the Module B extras: BP-method shift and the survival model;
- the paired comparisons.

Its keys mirror the report sections.
