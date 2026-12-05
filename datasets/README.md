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

Raw data is never committed. Download scripts live in `scripts/` and checksums are committed
alongside them so anyone can reproduce the exact files.
