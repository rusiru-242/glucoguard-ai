# What CI checks and what it does not

CI (`.github/workflows/ci.yml`) runs on a fresh clone. The datasets and trained models are
git-ignored, so they are not there. This page records which checks still run without them and
which do not.

Run the same jobs locally, in a fresh LF clone, before pushing:

```
powershell -File scripts/ci_local.ps1      # Windows
bash scripts/ci_local.sh                   # Linux / macOS / Git Bash
```

## Test tiers

| Tier | Marker | Runs in CI | Needs |
|---|---|---|---|
| Fresh clone | (none) | yes | the committed synthetic fixture models (`tests/fixtures/models/`) |
| Real models | `requires_models` | no (skipped) | `models/` (download the release bundle or retrain) |
| Real data | `requires_data` | no (skipped) | the processed splits under `datasets/**/processed/` |

The golden regression tests (`tests/integration/golden/`) use real models and VALIDATION
rows, so they are in the real-models and real-data tiers. Run them locally with
`scripts/test_all.ps1` / `scripts/test_all.sh` before any change that could affect
predictions.

## Generated frontend files

`scripts/export_frontend_meta.py --check` (contract job) compares the committed generated
files with what the script would write now.

| File | Checked in CI | Why |
|---|---|---|
| `frontend/openapi.json` | yes | built from the backend code alone |
| `frontend/src/api/schema.d.ts` | yes (`npm run gen:api` + `git diff`) | built from `openapi.json` |
| `frontend/src/generated/feature_display.json` | yes | built from `configs/feature_display.yaml` |
| `frontend/src/generated/model_cards.json` | yes | built from `reports/evaluation/model_cards/` |
| `frontend/src/generated/data_dictionary.json` | **no** | generation loads the model registry, which needs the real `model.joblib` files |
| `frontend/src/test/fixtures/models.json` | **no** | the `GET /models` response, which also needs the real registry |

Both unchecked files depend only on values stored in the committed `models/**/metadata.json`:
core fields, thresholds, input reference categories and validation metrics. The registry
still loads each `model.joblib` and checks its hash before any metadata is used, so CI cannot
build it.

Until that changes, regenerate both files with the real models present
(`python scripts/export_frontend_meta.py`) after any change to the model metadata, the
backend schemas or the templates, and commit them together with that change.

**Future work:** a metadata-only registry mode (no joblib load, no hash check, never used to
serve predictions) would let CI check both files from the committed metadata.

## Container job (GitHub Actions only)

The `container` job builds the Docker image, starts PostgreSQL, runs the Alembic migration as a
one-off step, starts the app and runs `scripts/smoke_test_deploy.py` against it. Runners have no
real models, so `deploy/ci/prepare_fixture_bundle.py` packages the synthetic fixture models into
a bundle with its own pinned SHA-256 (`deploy/ci/compose.ci.yml` mounts it over
`configs/release.yaml` and the fixture metadata over `models/`). The download, checksum and
per-model hash checks are the production ones. Prediction values mean nothing, and the image
size, cold start and memory it reports (job notices and step summary) are for the fixture
models: the real models' figures were measured locally (documentation/deployment.md).

`scripts/ci_local.*` do not run this job (it needs Docker); the default job list is
`backend, frontend, contract, security`.
