# Reproducing GlucoGuard AI from a fresh clone

GlucoGuard AI is a research prototype, not a clinical diagnosis tool. This guide rebuilds every
result in the repository from public data: download → build → train → explain → (evaluate) →
run the app. Every step is deterministic (fixed seeds, configs in `configs/`, hash-checked
inputs and outputs).

Timings were measured on the development machine (Windows 11, 12 logical CPUs, Python 3.11.9)
and will differ elsewhere. Rows marked *measured (Phase 11)* come from
`scripts/verify_reproducibility.py` (reports/reproducibility/verify_result.json); the others
come from the run logs and reports of the phase that produced them.

## 0. Requirements

- Python 3.11, Node 20+ (22 used in CI), Git; about 1 GB of free disk.
- Network access for the downloads (CDC NHANES, NCHS linked mortality files, UCI Machine
  Learning Repository, Pima CSV). Respect each dataset's terms
  ([documentation/datasets/](datasets/README.md)).

## 1. Clone and install (5-10 min)

```bash
git clone https://github.com/rusiru-242/glucoguard-ai.git
cd glucoguard-ai
python3.11 -m venv .venv && source .venv/bin/activate     # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt            # exact versions (requirements.txt = ranges)
python -m pip install -e . --no-deps
cp .env.example .env                                      # local SQLite needs no changes
cd frontend && npm ci && cd ..
```

Check the fresh clone (no data or models needed; about 5 min):

```bash
pytest -m "not requires_models and not requires_data"
```

## 2. Download the raw data (network-bound)

```bash
python scripts/download_all.py      # about 190 MB; idempotent; verifies every file's checksum
```

The script exits 1 if a required file fails its checksum. Raw data stays git-ignored.

## 3. Build the processed datasets

```bash
python scripts/build_datasets.py
python scripts/verify_datasets.py
```

Writes the train / validation / test splits of all three modules and the `SPLITS.json`
manifests (every split's SHA-256). The committed manifests are the reference: a rebuild must
reproduce them exactly. Time: **BUILD_TIME** *(measured, Phase 11)*.

## 4. Train

```bash
python scripts/train_module_a.py              # Module A: 2 labels x 4 candidates
python scripts/train_module_b.py              # Module B: 4 complications + exploratory Cox model
python scripts/train_module_b_variants.py     # kidney_reduced (primary kidney) and no-BP variants
python scripts/train_module_c.py              # Module C: 5 candidates + sensitivity analyses
python scripts/risk_tiers_module_c.py         # Module C presentation tiers (metadata only)
```

| Step | Time | Source |
|---|---|---|
| Module A, both labels | **A_FULL** | estimated from the Phase 11 single-model retrain x candidates |
| Module B, all complications + survival | **B_FULL** | estimated likewise |
| Module C, all candidates | 50.8 min | reports/module_c/validation_report.md |
| One selected model per module (A elevated_risk LR, B cardiovascular LR, C random forest incl. sensitivity analyses) | **RETRAIN_TIMES** | *measured, Phase 11* |

Selection, calibration and thresholds follow the pre-registered rules in the training configs
(see the decisions log in CLAUDE.md). Training never opens a test split (refused in code).

## 5. Explanations

```bash
python scripts/explain_models.py --backgrounds   # SHAP backgrounds (500 TRAIN rows per model)
python scripts/explain_models.py                 # global summaries -> reports/xai/
```

## 6. Test evaluation (locked)

The independent test sets were evaluated **once**, in Phase 07 (`scripts/evaluate_all.py`,
about 12 min). The lock file `reports/evaluation/TEST_RUN.json` records that run and the hashes of
every test split and model file; a second run is refused without `--rerun-reason`, which must be
logged. To reproduce the evaluation without touching the lock, compare against the committed
`reports/evaluation/test_results.json` after confirming your models and test splits match the
recorded hashes (stage 3 below does this).

## 7. Verify reproducibility

```bash
python scripts/verify_reproducibility.py
```

In a scratch copy (this checkout is never written) it rebuilds the datasets from raw and compares
the `SPLITS.json` manifests, retrains one selected model per module and compares its metadata,
coefficients and validation predictions, and confirms the test-evaluation lock is untouched.
Result of the Phase 11 run: **REPRO_RESULT**. Total time: **REPRO_TOTAL**.

## 8. Run the app

```bash
# API (SQLite by default from .env.example)
python scripts/run_api.py                          # http://127.0.0.1:8000/api/v1/docs
# frontend
cd frontend && npm run dev                         # http://localhost:5180
```

Golden check of the served outputs against the committed files (needs the models and splits):

```bash
pytest tests/integration
```

## 9. Full local test suite

```bash
scripts/test_all.sh            # or scripts/test_all.ps1 on Windows
```
