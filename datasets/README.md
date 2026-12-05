# datasets/

Data for the three prediction modules, one sub-folder per module:

| Folder | Module | Source |
|---|---|---|
| `early_detection/` | A – Early Detection | CDC NHANES (Pima Indians as external check) |
| `complications/` | B – Complication Intelligence | To be decided in Phase 02 |
| `readmission/` | C – Hospital Outcome | UCI Diabetes 130-US Hospitals |

Each module folder has three stages:

- `raw/` – files exactly as downloaded. **Git-ignored. Never edit in place.**
- `interim/` – intermediate cleaning output. **Git-ignored.**
- `processed/` – model-ready tables produced by the pipeline in `modules/`.
- `external/` – external sanity-check data (e.g. Pima under `early_detection/`). **Git-ignored.**
- `MANIFEST.json` – per-module provenance: source URL, sha256, bytes, rows, cols and
  download date for every file. **Committed**; written by the download and verify scripts.

Raw data is never committed. To fetch and verify everything:

```bash
python scripts/download_all.py      # idempotent; --dry-run to preview, --force to re-download
```

Sources, file names and validation rules: `configs/datasets.yaml`. Dataset cards:
`documentation/datasets/`. Module B reuses the 2011-2018 NHANES files from
`early_detection/raw/nhanes/`.
