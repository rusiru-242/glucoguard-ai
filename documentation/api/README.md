# GlucoGuard AI API (v1)

Research prototype. Not for diagnosis or treatment decisions.

Interactive docs: `http://127.0.0.1:8000/api/v1/docs` (ReDoc at `/api/v1/redoc`, schema at
`/api/v1/openapi.json`). Start the server with `python scripts/run_api.py`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness (no key needed) |
| GET | `/ready` | 200 with model versions when every model loaded and verified, else 503 |
| GET | `/models` | Models, roles, thresholds, validation and test metrics (from generated files) |
| GET | `/models/{model_id}/evaluation` | Phase 07 dashboard JSON for one model |
| GET | `/models/{model_id}/explanations/global` | Phase 08 global SHAP summary |
| POST | `/predict/early-detection` | Module A, one person |
| POST | `/predict/complications` | Module B, one person (`include_exploratory`, `include_research_models`) |
| POST | `/predict/readmission` | Module C, one encounter |
| POST | `/predict/combined` | A+B+C for one patient ([combined.md](combined.md)) |
| GET | `/templates/{module}.csv` / `.xlsx` | Upload templates (xlsx has a data dictionary) |
| POST | `/batch/{module}` | Upload CSV/XLSX, returns 202 + `job_id` |
| GET | `/batch/jobs/{job_id}` | Status, progress, counts, errors summary |
| GET | `/batch/jobs/{job_id}/summary` | Counts per module and risk tier |
| GET | `/batch/jobs/{job_id}/results?format=csv\|xlsx` | Per-row results |

`{module}` is `early-detection`, `complications`, `readmission` or `combined`. All paths are under
`/api/v1`.

## Responses

Individual endpoints return the predictor output unchanged, plus `model_versions`. Every
response carries `disclaimer`. `explain` (default `true`) adds the explanation blocks described
in [explanation_schema.md](explanation_schema.md); a UI should show `direction` and `share` only.

## Batch

- Files are checked by extension **and** content (415), size (`MAX_UPLOAD_MB`, 413) and rows
  (`MAX_BATCH_ROWS`, 422). Rows are scored independently: a bad row is `invalid` and does not
  stop the job.
- Only `""`, `NA`, `N/A`, `n/a`, `NaN`, `nan` and `#N/A` count as empty cells. "None" and "NULL"
  are kept as text (Module C: lab not done; IDS description). `patient_id` is always text.
- `explain`: `none`, `high_risk` (default: top-3 columns only for rows in the positive / high
  category) or `all` (every row; refused with 422 above `EXPLAIN_ALL_MAX_ROWS_C` Module C rows).
- Status: `queued` -> `running` -> `done` | `failed`. Results expire after `RESULTS_TTL_HOURS`
  (410). See [privacy.md](privacy.md).

## Errors

Errors use `application/problem+json`:
`{type, title, status, detail, field_errors: [{loc, msg, type}], request_id}`. Every response
has an `X-Request-ID` header (the caller's, if it is safe, or a new one).
