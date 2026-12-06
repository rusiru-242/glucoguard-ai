# API privacy and data retention

GlucoGuard AI is a **research prototype**, not a clinical tool. The API is built to keep as little
patient data as it can while still allowing results to be downloaded and audited. This page
describes what is stored, for how long, and what never leaves the request.

## Settings

| Setting | Default | Effect |
|---|---|---|
| `STORE_INPUTS` | `false` | Persist the submitted input fields with each prediction record, and keep uploaded batch files |
| `RESULTS_TTL_HOURS` | `24` | Batch results files are deleted this long after the job finishes |
| `CLEANUP_INTERVAL_MINUTES` | `15` | How often the clean-up task looks for expired results |
| `API_KEY` | empty | If set, every `/api/v1` request except `/health` and `/ready` needs `X-API-Key` |
| `CORS_ORIGINS` | `http://localhost:5173` | Browser origins allowed to call the API |

## What is stored

**`prediction_records`** (one row per module per patient, for individual and batch requests):

- module, status, the predictor's outputs (probabilities, categories, flags, explanation
  blocks), model versions, request ID, timestamp;
- `patient_id`: the caller's **pseudonymous** identifier, exactly as sent. Do not send names,
  record numbers or other direct identifiers; the API cannot tell the difference;
- `inputs`: **empty (`NULL`) unless `STORE_INPUTS=true`**.

Explanation blocks contain the values of the features they mention (for example "BMI of 33.0
kg/m²"), so the outputs themselves include some input values. Clear the records table if this
is not acceptable for a deployment.

**`batch_jobs`**: module, status, explain mode, options, file type (`csv` / `xlsx`; the original
file name is **not** stored), row counts, progress, status counts, the summary used for charts,
an errors summary (row numbers, field names and validation messages, never the rejected values),
model versions, timestamps and a failure reason. A failure reason holds only the error type
(for example `processing failed (ValueError)`), never the exception message, which could quote
a value.

**`audit_log`**: endpoint as a route template (for example `POST /api/v1/batch/{module}`),
timestamp, request ID, module, HTTP status, job ID, row count and status counts (for example
`{"ok": 3, "invalid": 1}`). **No patient IDs and no field values.**

## Files

Batch uploads are written to `JOBS_DIR/<job_id>/input.csv|xlsx` while the job runs.

- With `STORE_INPUTS=false` (default) the upload is deleted as soon as the job finishes or fails,
  and immediately if the upload is rejected (wrong type, too large, too many rows).
- Results (`results.parquet`, `results.csv`, and `results.xlsx` once requested) are deleted
  `RESULTS_TTL_HOURS` after the job finishes. Afterwards the results endpoint returns **410 Gone**;
  the job status, counts and summary stay in the database.
- On startup, jobs left `queued` or `running` by a previous process are marked `failed` and their
  results expire at once.

## Logs

Logs are JSON lines on stderr. The access log records method, path (without the query string),
status, duration and request ID. Job logs record job ID, module, row count and error type.
Field values, patient IDs and request bodies are **never** logged; validation errors returned to
the caller omit the rejected input value. Tests check that distinctive patient values do not
appear in captured logs, `audit_log` or `batch_jobs`
(`tests/backend/test_privacy.py`).

## Deployment notes

- Use TLS in front of the API; the API itself does not terminate TLS.
- Set `API_KEY` (or put the API behind an authenticating gateway) for anything other than local use.
- Records are not deleted automatically; only results files have a TTL. Delete old
  `prediction_records` with a scheduled job if the deployment requires it.
- The explainers read a fixed sample of TRAIN rows (`xai_background.json` positions) at startup,
  so the processed training splits must be present on the server. They are NHANES / UCI public
  research data, not user uploads.
