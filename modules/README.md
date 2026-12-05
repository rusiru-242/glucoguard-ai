# modules/

Reusable, tested code for the three independent prediction engines.

- `early_detection/` – Module A: diabetes risk screening for adults with no diagnosed diabetes.
- `complication_intelligence/` – Module B: one model per complication (kidney, cardiovascular,
  neurological, eye) for diagnosed patients.
- `hospital_outcome/` – Module C: 30-day readmission risk at discharge.

Each module owns its preprocessing, training and prediction logic. Shared evaluation,
explainability and utility code lives in `shared/`. Notebooks must not contain logic that the
pipeline depends on — move it here with tests.

Every module must return `not_applicable` or `insufficient_data` instead of a guessed prediction
when a patient is not eligible or required fields are missing.
