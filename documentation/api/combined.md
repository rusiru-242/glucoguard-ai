# Combined A+B+C prediction

`POST /api/v1/predict/combined` takes one patient in sections and runs every module that applies.
Each module has its own `status`; an invalid or missing field in one module never blocks another.

## Sections

| Section | Fields (from the module schemas) |
|---|---|
| `demographics` | age, sex, race/ethnicity, education, income-to-poverty ratio, pregnancy |
| `measurements` | BMI, waist, height, weight, blood pressure |
| `labs` | HbA1c, total and HDL cholesterol, uric acid, creatinine, BUN |
| `diabetes` | diagnosed diabetes, age at diagnosis or duration, insulin, pills, any diabetes medication |
| `history` | told of high BP, BP medication, high cholesterol, CVD history, smoking, alcohol, sedentary time |
| `hospital_encounter` | the Module C encounter fields (optional) |

Section models are generated from the module schemas (`backend/app/schemas/combined.py`), so the
types match the individual endpoints. Ranges are checked by each module, so an out-of-range value
makes only the modules that use it `invalid`, with `field_errors` located by section
(for example `["measurements", "diastolic_bp"]`).

## Routing

The API calls each predictor; the predictors' own eligibility rules decide the status.

- **Module A (early detection)** - always called. Patients with diagnosed diabetes, or taking
  insulin or diabetes pills, get `not_applicable` from the predictor.
  When `taking_diabetes_medication` is not given, it is derived from `taking_insulin` /
  `taking_diabetes_pills`.
- **Module B (complications)** - always called. Patients without diagnosed diabetes get
  `not_applicable`.
- **Module C (readmission)** - called only when `hospital_encounter` is given. Otherwise it is
  `not_applicable` with the reason "no hospital_encounter given: Module C (readmission) was not
  run", and no Module C model version is listed.

## Required fields (`strict=true`)

`POST /api/v1/predict/combined?strict=true` (and the same option on `/early-detection`,
`/complications` and `/readmission`) returns **422** with the problem type
`required-fields-missing` when a module that would run lacks an input its served models use
(configs/required_fields.yaml, generated from the model metadata by
scripts/build_required_fields.py). Each `field_errors` entry names the field (`loc`, e.g.
`["labs", "creatinine"]`), the module and models, and the alternatives that satisfy it
("give bmi or height_cm + weight_kg"). Modules that would not run (`not_applicable`) require
nothing; a field needed by several modules is reported once. On `/complications`,
`include_research_models` and `include_exploratory` add the research models' inputs (BUN,
uric acid; history of cardiovascular disease).

The default is `strict=false`: missing values are imputed and the estimate is less certain,
exactly as before (batch uploads always work this way). The web form sends `strict=true`.

## Module C defaults from the patient

When the encounter omits them:

- `age_years` comes from `demographics.age_years`, unless `age_band` is given;
- `gender` from `demographics.sex` (`male` -> `Male`, `female` -> `Female`);
- `race` from `demographics.race_ethnicity`: `nh_white` -> `Caucasian`, `nh_black` ->
  `AfricanAmerican`, `mexican_american` and `other_hispanic` -> `Hispanic`, `nh_asian` ->
  `Asian`, `other_multi` -> `Other`.

UCI has no category for every NHANES group; the mapping is a convenience, and an explicit
encounter value always wins.

## Batch

`POST /api/v1/batch/combined` takes the same fields flattened into one row
(`GET /api/v1/templates/combined.csv`); encounter fields carry the prefix `encounter_`. A row
with every `encounter_` cell empty has no encounter. Results have `a_`, `b_` and `c_` prefixed
columns from each module's batch output. Template columns used by the models carry a
trailing `*` (dropped when a file is read); the job summary's `rows_missing_required` counts,
per module, the rows it scored although a required input was empty.
