# Explanation JSON (schema 1.0)

> Research prototype, not for clinical diagnosis. An explanation describes how a model
> arrived at its estimate. It does not describe the cause of any condition.

This schema is produced by `shared/explainability/patient.py` (Phase 08). The Phase 09 API
returns it unchanged, and the Phase 10 UI draws its waterfall from it. Friendly names, units
and phrases come from [configs/feature_display.yaml](../../configs/feature_display.yaml),
which the API and UI also read.

## Where it appears

| Call | Location of the block |
|---|---|
| Module A `predict_one(record, explain=True)` | `explanation` (elevated-risk model) and `lab_test_explanation` (lab-test prompt model) |
| Module B `predict_one(record, explain=True)` | `complications.<name>.explanation`, for each complication whose status is `ok` |
| Module C `predict_one(record, explain=True)` | `explanation` |

**Rules:**
- A block is added only when the result (Module B: the complication) has status `ok`.
  `not_applicable`, `insufficient_data` and `invalid` never carry one.
- The exploratory survival model is never explained.
- **Module B kidney.** `complications.kidney` is served by the reduced kidney model
  (`kidney_reduced`, no BUN or uric acid), the primary kidney result from Phase 07. Its block has
  `model_id` `module_b.kidney_reduced`. The full kidney model (with BUN and uric acid, which are
  themselves kidney-function markers) is a research model: it appears only with
  `include_research_models=True`, as `complications.kidney_full` (marked `research_model: true`,
  `model_id` `module_b.kidney`). Batch output adds `kidney_full_*` columns only in that case.
- With `explain=False` (the default), the output is exactly what it was before Phase 08.

## Explanation block

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | `"1.1"` |
| `model_id` | string | e.g. `module_b.kidney_reduced` |
| `model_version` | string | same as the prediction's model version |
| `method` | string | `SHAP LinearExplainer` or `SHAP TreeExplainer` |
| `explained_output` | string | `log_odds` (logistic regression) or `probability` (random forest); see below |
| `background` | object | `{source: "TRAIN", rows}`: the fixed TRAIN sample used as the reference |
| `base_value` | number | the model's average output over the background, on the explained scale |
| `model_output` | number | the model's output for this person, on the explained scale |
| `probability` | number | the calibrated probability (the prediction shown to users) |
| `top_increasing` | item[] | up to 3 display items (provided features or groups) with the largest positive contributions, largest first |
| `top_decreasing` | item[] | up to 3 display items with the largest negative contributions, most negative first |
| `not_provided` | object | the features whose value was not provided, and their summed contribution (below) |
| `text` | string | plain-language summary (rules below) |
| `waterfall` | object | data for the waterfall chart (below) |
| `details` | detail[] | every feature's raw contribution, largest absolute first; research use, not for patient display |
| `notes` | string[] | the calibration note, the missing-value note when it applies, and the closing statement |

### Item (`top_increasing[]`, `top_decreasing[]`)

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | `feature` (one model feature) or `group` (a display group, below) |
| `feature` | string | model feature name, e.g. `BMXBMI`; for a group, the group key, e.g. `blood_pressure` |
| `name` | string | friendly name, e.g. `BMI` or `Blood pressure` |
| `value` | number, string or null | the value the model used, after the input conventions (e.g. age above 80 scored as 80). `null` means not provided; the model then used the training median or the "Missing" category |
| `value_display` | string | e.g. `34.2 kg/m²`, `yes`, `not provided` |
| `unit` | string or null | e.g. `kg/m²` |
| `phrase` | string | readable phrase, e.g. `BMI of 34.2 kg/m²` |
| `direction` | string | `higher` or `lower`: whether the item moved the estimate up or down |
| `share` | number | the item's \|contribution\| as a percentage of all display-level \|contributions\| (one decimal; see "UI-safe fields") |
| `contribution` | number | SHAP value on the explained scale; for a group, the sum over its provided members. **Not for display** |
| `members` | array | for a group: `{feature, name, value, value_display}` for each provided member, in config order; `[]` for a feature |

For a group, `value` and `unit` are null, and `value_display` lists the members (e.g.
`systolic 142 mmHg, diastolic 80 mmHg, told of high blood pressure: yes`).

### Display groups

Correlated features split credit between them in SHAP, so one of them can look protective
next to another that looks harmful (e.g. "told of high blood pressure" against blood pressure
medication in some logistic regression models). In patient-facing output their contributions
are summed into one item. The groups are defined in `configs/feature_display.yaml`
(`groups`):

| Group | Members (where the model has them) |
|---|---|
| Blood pressure | systolic, diastolic, told of high blood pressure, blood pressure medication, high blood pressure (measured or treated) |
| Body size | BMI, waist circumference, waist-to-height ratio, height, weight |
| Alcohol use | drinks per drinking day, alcohol in the past year |
| Prior hospital use (Module C) | inpatient admissions, emergency visits, outpatient visits, all visits in the prior year |

- Only provided members are summed. A not-provided member goes to `not_provided`.
- Grouping is presentation only: the SHAP values are unchanged. Each feature keeps its own
  contribution in `details` (with its `group`).
- The sum over display items, plus `not_provided.contribution`, equals the sum of
  `details[].contribution` (tested).
- Features not listed in a group (e.g. BMI category, age group) are shown on their own.

### Values not provided

A value counts as **not provided** when it is null / NaN, or the categorical category
`"Missing"`. The model imputed it (training median, or the "Missing" category), so its
contribution reflects the missingness pattern of the training data rather than anything about
the person. These features:

- never appear in `top_increasing`, `top_decreasing` or `text`;
- are summed in `not_provided`: `{features: [friendly names], direction, share,
  contribution}`, where `direction` is `higher`, `lower` or `none` (net effect) and `share`
  is the percentage of all display-level |contributions| that they carry (each not-provided
  feature counted separately);
- add the sentence *"Some values were not provided, so this estimate is less certain."* to
  `text` (before the closing statement) and to `notes` when `share` is at least
  `missing_note_min_share` in `configs/feature_display.yaml` (0.05, i.e. 5 %).

For a provided numeric value, the small contribution of its missing-indicator column (value 0
versus the background's rate of missingness) stays with the feature.

### Detail (`details[]`)

| Field | Type | Meaning |
|---|---|---|
| `feature`, `name`, `value`, `value_display` | | as in an item |
| `not_provided` | boolean | the value was not provided (see above) |
| `group` | string or null | the display group the feature belongs to |
| `contribution` | number | SHAP value on the explained scale |

`base_value` plus the sum of `details[].contribution` equals `model_output`, within 1e-4.

### `waterfall`

| Field | Type | Meaning |
|---|---|---|
| `base_value` | number | where the chart starts |
| `steps[]` | array | the 10 largest display items (provided features and groups) by absolute contribution, then one `"N other features"` step holding the sum of the rest, then one `"Values not provided"` step when any value was not provided. Each step has `feature` (null for the summary steps), `name`, `value_display`, `direction`, `share` and `contribution` |
| `model_output` | number | where the chart ends. `base_value` plus the sum of the steps equals `model_output`, within rounding |
| `output_space` | string | same as `explained_output` |

## UI-safe fields

**The UI shows `direction` and `share` only, never `contribution`, `base_value` or
`model_output`.**

- **Scales differ between models.** Contributions are log-odds for the logistic regressions
  and probability for the Module C random forest. The forest's `base_value` is about 0.43,
  far above the readmission rate, because of class weighting during training; calibration
  corrects the final probability but not the SHAP scale. Raw numbers would therefore look
  comparable across modules when they are not, and none of them is a change in the
  calibrated probability shown to the user.
- **`share`** = |contribution| / (sum of |contribution| over all display items + sum of
  |contribution| over every not-provided feature) × 100. The shares of the display items and
  of `not_provided` add up to 100 (within rounding). A share says how much of this
  explanation an item accounts for. It is not a percentage change in risk.
- **Waterfall.** Bars may be drawn to scale from `contribution`, but axes and labels must
  show `direction` and `share`, not the raw values. Show `probability` as the estimate.
- **Allowed wording**, for example: "Age (63 years): raised the estimate — 27 % of this
  explanation".
- `details` and raw contributions are for research use (reports, audits), not patient
  screens.

## What is explained

- **Logistic regression** (Module A, Module B): the log-odds of the base model.
  - Each contribution is coefficient × (value − background mean), summed over the feature's
    preprocessed columns.
- **Random forest** (Module C): the base model's probability.
  - A forest's log-odds is not additive over its trees, so the forest's own output is
    explained instead.
- **Calibration.** Sigmoid and isotonic calibration are applied after the base model and are
  monotonic (non-decreasing). They keep the order and direction of every contribution, but
  contributions are not in calibrated-probability units. Show `probability` as the estimate,
  and use contributions only to rank and sign features.
- **Background.** The reference ("average profile") is a fixed, seeded sample of at most 500
  TRAIN rows per model. Its row positions and hashes are in
  `models/<module>/<model>/xai_background.json`.
- **Features.** One-hot and missing-indicator columns are summed into the original feature,
  so race/ethnicity is a single item, for example.
- **Additivity.** `base_value` plus the sum of all contributions equals `model_output`, within
  1e-4. It is checked on every call.

## Text rules

- Features are "associated with a higher / lower estimated risk". The text never says
  "causes" or "because".
- No advice, and nothing addressed to the reader (never "you should").
- The text never says "diagnosis of".
- Values that were not provided are never named in the text.
- The text always ends with: *"This explains the model's estimate, not the cause of any
  condition. Research prototype — not for clinical diagnosis."*

## Batch mode

Call `predict_batch(data, explain="top3")`; the default is `explain="none"`, which adds no
columns. Each row then gets compact text columns:

| Module | Columns |
|---|---|
| A | `top_increasing`, `top_decreasing` (elevated-risk model); `lab_test_top_increasing`, `lab_test_top_decreasing` |
| B | `<complication>_top_increasing`, `<complication>_top_decreasing` |
| C | `top_increasing`, `top_decreasing` |

**Cell format:** `Name (value) [direction, share%]`, with items joined by `; `, and no raw
contributions. For example: `Age (63 years) [higher, 27%]; Race/ethnicity (non-Hispanic
Black race/ethnicity) [higher, 21%]`.

**Empty cells:** the cells are empty (null) for rows, or Module B complications, that are not
`ok`.

**Latency:** measured values are in `reports/xai/latency.json`. Module C batch explanations
are the slowest, because random-forest Tree SHAP with a background is much slower than the
linear models.

## Example (Module A, shortened)

```json
{
  "schema_version": "1.1",
  "model_id": "module_a.elevated_risk",
  "method": "SHAP LinearExplainer",
  "explained_output": "log_odds",
  "background": {"source": "TRAIN", "rows": 500},
  "base_value": -0.268034,
  "model_output": 1.862864,
  "probability": 0.6993,
  "top_increasing": [
    {"kind": "group", "feature": "body_size", "name": "Body size", "value": null,
     "value_display": "BMI 37.6 kg/m², waist 106 cm, waist-to-height ratio 0.64, height 165 cm, weight 102 kg",
     "unit": null,
     "phrase": "body size (BMI 37.6 kg/m², waist 106 cm, waist-to-height ratio 0.64, height 165 cm, weight 102 kg)",
     "direction": "higher", "share": 14.7, "contribution": 0.434171,
     "members": [{"feature": "BMXBMI", "name": "BMI", "value": 37.6, "value_display": "37.6 kg/m²"},
                 {"feature": "BMXWAIST", "name": "Waist circumference", "value": 106.1, "value_display": "106 cm"}]}
  ],
  "top_decreasing": [],
  "not_provided": {"features": ["Systolic blood pressure", "Diastolic blood pressure"],
                   "direction": "lower", "share": 8.0, "contribution": -0.105927},
  "text": "Compared with the average profile in the model's training data, age of 63 years, ... Some values were not provided, so this estimate is less certain. This explains the model's estimate, not the cause of any condition. Research prototype — not for clinical diagnosis.",
  "waterfall": {"base_value": -0.268034,
                "steps": [{"feature": "RIDAGEYR", "name": "Age", "value_display": "63 years",
                           "direction": "higher", "share": 26.9, "contribution": 0.791693},
                          {"feature": null, "name": "Values not provided", "value_display": null,
                           "direction": "lower", "share": 8.0, "contribution": -0.105927}],
                "model_output": 1.862864, "output_space": "log_odds"},
  "details": [{"feature": "RIDAGEYR", "name": "Age", "value": 63.0, "value_display": "63 years",
               "not_provided": false, "group": null, "contribution": 0.791693},
              {"feature": "on_bp_meds", "name": "Blood pressure medication", "value": 1.0,
               "value_display": "yes", "not_provided": false, "group": "blood_pressure",
               "contribution": 0.308148}],
  "notes": ["Contributions explain the model before calibration (log-odds); ...",
            "Some values were not provided, so this estimate is less certain.", "..."]
}
```

The numbers come from `reports/xai/module_a.elevated_risk/global_importance.json` (the
high-estimate VALIDATION example; full tables in `reports/xai/xai_report.md`). The example
is shortened: `top_increasing` shows only the body-size group (and two of its five members);
the waterfall shows two steps and `details` two entries. In this example, blood pressure
medication contributes +0.308 on its own (`details`) and "told of high blood pressure"
−0.157; the Blood pressure group shows their sum with the other provided member, +0.175
(share 5.9 %), which is outside the top three.
