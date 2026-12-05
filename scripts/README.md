# scripts/

Command-line entry points: dataset download (with checksum verification), training and
evaluation. Scripts should be thin wrappers that read a config from `configs/` and call code in
`modules/` or `shared/`.

| Script | Purpose |
|---|---|
| `download_all.py` | Download every dataset, verify, print summary; exit 1 if a required file failed |
| `download_nhanes.py` | NHANES XPT files (2011-2023 + optional 1999-2004 neuropathy set) |
| `download_linked_mortality.py` | NHANES public-use Linked Mortality Files + R read-in program |
| `download_uci_readmission.py` | UCI Diabetes 130-US Hospitals |
| `download_pima.py` | Pima Indians (external sanity check) |
| `verify_datasets.py` | Re-open and validate every file; refresh `datasets/<module>/MANIFEST.json` |

All download scripts accept `--dry-run` and `--force`.
