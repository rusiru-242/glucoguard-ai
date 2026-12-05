# Datasets

All datasets are downloaded by one command and are never committed:

```bash
python scripts/download_all.py          # download + verify + summary (idempotent)
python scripts/download_all.py --dry-run
python scripts/verify_datasets.py       # re-verify and refresh MANIFEST.json files
```

Every source URL, cycle, file name, target path and validation rule lives in
[`configs/datasets.yaml`](../../configs/datasets.yaml). Row/column counts, checksums and
download dates are recorded by the pipeline in `datasets/<module>/MANIFEST.json` (committed);
these documents intentionally do not repeat them by hand.

| Card | Used by | Role |
|---|---|---|
| [NHANES](nhanes.md) | Module A, Module B | Training cycles 2011-2018, held-out test cycle 2021-2023; 1999-2004 neuropathy set (optional) |
| [NHANES Linked Mortality](nhanes_linked_mortality.md) | Module B | Cardiovascular mortality follow-up (survival) |
| [UCI Diabetes 130-US Hospitals](uci_diabetes_130.md) | Module C | 30-day readmission |
| [Pima Indians Diabetes](pima.md) | Module A | Limited external sanity check only |

Also see:
- [Module B dataset decision](module_b_dataset_decision.md)
- [Data dictionary](data_dictionary.md)

> Research prototype — not a clinical diagnosis tool. None of these datasets supports
> claims of diagnostic accuracy.
