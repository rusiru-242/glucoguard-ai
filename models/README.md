# models/

Saved model artifacts. Binary files (`*.pkl`, `*.joblib`) are git-ignored; each model is saved
together with a metadata file (features, version, training data hash, metrics written by the
evaluation pipeline) which may be committed.

`xai_background.json` (Phase 08) records the seeded TRAIN rows used as the SHAP background for
each selected model: seed, row positions, and the hashes of the model, its metadata and the TRAIN
file. The cached rows (`xai_background.parquet`) are git-ignored and rebuilt by
`python scripts/explain_models.py --backgrounds`.
