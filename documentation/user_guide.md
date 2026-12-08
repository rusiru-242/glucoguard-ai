# User guide

How to use GlucoGuard AI: the web app (assessment, report, batch, model performance) and the API.

> **Research prototype — not a clinical diagnosis tool.** Estimates come from models trained on
> public research data. They do not diagnose any condition and must not be used for diagnosis,
> treatment or discharge decisions. On the public demo, enter **fictional data only**.

## 1. What each module answers

| Module | Who it applies to | What you get |
|---|---|---|
| A – Early detection | Adults 20+ without diagnosed diabetes, not pregnant, not on diabetes medication | Probability that a single HbA1c would be ≥ 5.7 %, a risk category, and possibly the prompt "Consider an HbA1c or fasting glucose test" |
| B – Complication associations | Adults 20+ with diagnosed diabetes | For kidney, cardiovascular, eye and neuropathy: how strongly the profile is associated with that complication being present (not a forecast) |
| C – 30-day readmission | A hospital encounter at discharge (not to death or hospice) | Probability of readmission within 30 days and a tier: Lower, Average or High risk |

Each module also returns a **status**:

| Status | Meaning |
|---|---|
| `ok` | Scored. |
| `not_applicable` | The person is outside the module's population. Examples: Module A for someone with diagnosed diabetes; Module C without a hospital encounter, or after a discharge to hospice. |
| `insufficient_data` | A required field is missing. The response lists which one. Each module needs its own core fields; for Module A these are age, sex, BMI or waist, and systolic blood pressure. |
| `invalid` (batch only) | The row fails a range or type check. The reason is given. |

A module never guesses: if it cannot score, it says why.

## 2. Individual assessment (Assessment page)

1. **Start.** Open **Assessment**. To try it, click **Load an example**: *P1 Healthy adult*,
   *P2 High-risk adult*, *P3 Diagnosed patient*, *P4 Hospital discharge* or *P5 Low-risk
   discharge*. These examples are fictional; their expected outputs are listed in the
   [manual test sheet](testing/manual_test_sheet.md).
2. **Fill the steps, in this order.** Patient & demographics, Body measurements, Blood
   pressure, Lab results, Lifestyle & history, Diabetes and Hospital encounter.
   - Fields marked `*` are **required for the modules that will run**: every input that a
     model of such a module uses (BMI, waist-to-height ratio and the other computed values
     count through the inputs they come from). Which modules run follows your answers, so
     the stars change live: Module A's inputs while the person is not diagnosed, not treated,
     20 or over and not pregnant; Module B's four complication models once "diagnosed" is
     yes; Module C's inputs while **Patient is being discharged from hospital** is on. The
     questions that decide this (age, sex, diagnosis, insulin, pills, and pregnancy for a
     woman not diagnosed) are always required. Research view adds the research models'
     inputs (BUN, uric acid, history of cardiovascular disease) when Module B runs. Skip
     rules apply: no drinks per day after "no alcohol in the past year", no blood-pressure
     medication after "never told of high blood pressure". The 23 diabetes drugs keep their
     default "No", which counts as an answer.
   - Every choice list starts empty ("Select…"), so nothing is chosen for you. An empty
     required field shows "Required for Module …" under it once you leave it; it does not stop
     you moving to the next step. Per-module counts are in
     [form_fields.md](form_fields.md#required-per-module).
   - Computed values appear read-only where they belong: BMI and waist-to-height ratio (Body
     measurements), high blood pressure, measured or treated (Blood pressure), non-HDL
     cholesterol (Lab results), years since diagnosis (Diabetes) and, for the hospital
     encounter, the age band (from age) and "diabetes medication" (from the drug list).
   - Some questions appear only when they apply: pregnancy for women; age at diagnosis and
     HbA1c only for people diagnosed with diabetes (HbA1c is never sent otherwise, because it
     defines the Module A screening label).
   - **Research view** (switch at the top) also asks for the inputs only research models use
     (BUN, history of cardiovascular disease) and adds those models to the report.
   - **Hospital encounter** appears when **Patient is being discharged from hospital** is
     switched on. It has five parts: Admission, This stay, Prior visits (past year), Diagnoses
     and Labs & medications during the stay. Each diagnosis is one search box: type an ICD-9
     code or part of its name (the list shows the official names of the codes in the training
     data), or enter an ICD-10 code (mapped at chapter level, an approximation). The 23
     diabetes drugs are collapsed, each "No" until you change it (Steady, Up or Down).

   Units are shown next to each field, and values outside plausible ranges are rejected with a
   message. Every field, its place on the form and the models that use it are listed in
   [form_fields.md](form_fields.md).
3. **Review.** Each step button shows "*n* missing" or "Complete". The **Modules that will
   run** panel and the Review step list, per module, the required fields still missing, each
   a link that opens its step and puts the cursor in it. Then everything you entered, in form
   order. The API's answer is what the report shows; the report ends with the same list
   ("Information provided", printed on its own page).
4. **Submit.** **Get report** stays disabled until every required field is filled in and every
   value is in range; the summary above it ("3 required fields missing") links to each one.
   The form sends the request with `strict=true`, so the API checks the same rule again. The
   report opens.

Your entries stay in this browser tab's memory only. They are lost when you close or reload the
tab, and are never written to browser storage.

## 3. Reading the report (Report page)

Each module card shows:

- **Probability.** The calibrated estimate.
- **Category or tier.** It comes from thresholds fixed on validation data. For Modules A and B,
  the threshold was chosen so that about 80 % of people with the condition in the validation
  data were above it. That means many flagged people do not have the condition: read the PPV on
  the Model performance page.
- **Top factors.** Up to three inputs that pushed the estimate up and three that pushed it down,
  with their share of the total effect. They are associations inside the model, not causes.
  "Values not provided" groups the effect of missing inputs; when it is large, the estimate is
  less certain.
- **Model version.** The exact model that produced the estimate.

Other features:

- **Research view** (off by default) adds:
  - the full kidney model (with BUN and uric acid);
  - the exploratory cardiovascular-mortality model.

  Neither supports any claim. Both need BUN, uric acid and history of cardiovascular
  disease, which the form asks only in Research view: if they were not entered, the report
  says so and does not run them.
- **Download PDF** opens the browser's print dialog for an A4 report; choose "Save as PDF".
  The suggested file name is `GlucoGuard_Report_<PatientID>_<date>.pdf`. The printed report
  has:
  - **On every page:** a header with the logo, a report ID (random, made in your browser),
    the patient ID and the time it was generated, and a footer with the app version and
    "Page X of Y".
  - **Page 1, Summary:** an "At a glance" table (one row per model: status, risk category,
    probability, population baseline, what it means, or why it did not run) and how many of
    each module's inputs were provided.
  - **Information provided:** every input in the form's order, with units; calculated values
    are marked and their formulas are footnotes. A "Not provided" list per module says which
    inputs the model had to fill in from its training data.
  - **Module details:** each estimate with a gauge (baseline and threshold marks), the
    baseline / threshold / sensitivity / PPV grid and the top factors.
  - **How to read this report:** the terms, methods and limitations, and the model versions.

  The optional **Prepared for** label next to the report ID is printed only: it is never sent
  to the server or stored. The report is built from what is already in the tab's memory; the
  printout is always light, also in dark mode.

## 4. Batch predictions (Batch page)

1. **Choose a module** (A, B, C or combined) and download its **CSV or Excel template**. The
   Excel template has a data-dictionary sheet. Keep the column names; extra columns are
   ignored. Columns the models of a module use carry a `*` (`age_years*`; the dictionary's
   `required_for` column says which module). The mark may stay in your file: it is dropped
   when the file is read.
2. **Fill one row per patient.** Use `patient_id` for your own pseudonymous identifier. Never
   enter names or record numbers.
3. **Upload the file and choose explanations:**
   - `none`: fastest;
   - `high_risk` (default): top factors only for rows in the positive category;
   - `all`: every scored row. For Module C this is capped at 1,000 rows per file, because forest
     explanations are slow.
4. **Wait for the job.** Progress updates as chunks finish. Each row has its own status.
   Batch files stay lenient: an empty `*` cell is allowed, the row is scored and its estimate
   is less certain. The summary counts, per module, the rows scored with a required input
   missing ("Rows missing required inputs").
5. **Open a row** to see its details, then download **CSV** or **Excel**.
   - Text cells that start with `=`, `+`, `-` or `@` are prefixed with `'`, so that
     spreadsheets do not run them as formulas.
   - On the public demo every row also carries the notice "Public research demo — do not enter
     real patient information."

Limits (defaults):

| Limit | Value |
|---|---|
| File size | 10 MB |
| Rows | 50,000 |
| Columns | 300 |
| Uploads | 10 per minute per client |

Result files are deleted 24 hours after the job finishes. The job's counts are kept.

## 5. Model performance and Methods pages

- **Model performance** shows, for every model:
  - the test-set results with 95 % confidence intervals;
  - the operating point (sensitivity, specificity, PPV, share flagged);
  - calibration;
  - decision curves;
  - subgroup results (gaps are flagged);
  - all pre-registered candidates;
  - global explanation (relative importance).
- **Methods & limitations** lists the data, methods, limitations and references.

## 6. Using the API

Interactive documentation: `/api/v1/docs` (OpenAPI at `/api/v1/openapi.json`). Main endpoints:

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/predict/early-detection`, `/complications`, `/readmission` | One module, one patient |
| `POST /api/v1/predict/combined` | A + B + C report for one patient |
| `...?strict=true` on the four above | 422 (`required-fields-missing`, `field_errors`) if an input a model of a module that would run uses is missing; default `false` scores as before |
| `POST /api/v1/batch/{module}?explain=high_risk` | Upload a CSV / XLSX file (module: `early-detection`, `complications`, `readmission`, `combined`) |
| `GET /api/v1/batch/jobs/{job_id}` | Job status and counts |
| `GET /api/v1/batch/jobs/{job_id}/results?format=csv` | Download results (`csv` or `xlsx`) |
| `GET /api/v1/templates/{module}.csv` | Template with one fictional example row |
| `GET /api/v1/models` | Models, versions and test results |
| `GET /api/v1/health`, `/ready` | Liveness; readiness (all models loaded and verified) |
| `GET /api/v1/limits` | This deployment's batch limits: rows per file, upload size, default and allowed `explain` modes |

Example, using the fictional example request from the OpenAPI document:

```bash
curl -s https://<host>/api/v1/openapi.json \
  | python -c "import json,sys; d=json.load(sys.stdin); print(json.dumps(d['paths']['/api/v1/predict/combined']['post']['requestBody']['content']['application/json']['examples']['diagnosed_with_encounter']['value']))" \
  > patient.json
curl -s -X POST https://<host>/api/v1/predict/combined \
  -H "Content-Type: application/json" -d @patient.json
```

Every response carries a `disclaimer` and the `model_versions` it used. Field-by-field details:
[documentation/api/](api/README.md). Privacy: [documentation/api/privacy.md](api/privacy.md).

## 7. Troubleshooting

| Message or code | Cause | What to do |
|---|---|---|
| A module shows `insufficient_data` | A required field is missing | Add the listed field(s) |
| A module shows `not_applicable` | Outside the module's population | Expected; see section 1 |
| 422 on a prediction | A value is out of range or has the wrong type | Read the field error in the response |
| 413 / 415 / 422 on upload | File too large / wrong type / empty, unreadable or too many rows | Use the template; check the limits in section 4 |
| 429 | Too many requests from your address | Wait the number of seconds in `Retry-After` |
| 410 on a download | The result files expired (24 h) | Upload the file again |
| 503 or "not ready" | Models are loading, or failed verification | Wait; if it persists, the operator checks the container log |
| The page is slow to open | The hosting platform woke the app from sleep | Wait for the cold start; it continues normally |
