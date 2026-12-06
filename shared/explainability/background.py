"""SHAP background: a fixed, seeded sample of labelled TRAIN rows per model.

``xai_background.json`` (committed next to metadata.json) records the seed, the row positions
in the labelled TRAIN split, and the hashes of the model, its metadata and the TRAIN file, so
the same background can be rebuilt and checked. ``xai_background.parquet`` caches the rows
(git-ignored, like the model binaries). A background whose hashes no longer match the model
is refused.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from shared.explainability.data import load_split
from shared.utilities.download import sha256_file, sha256_text

JSON_NAME = "xai_background.json"
PARQUET_NAME = "xai_background.parquet"


class BackgroundError(RuntimeError):
    """The background is missing or does not belong to this model version."""


def model_features(meta: dict[str, Any]) -> list[str]:
    f = meta["features"]
    return list(f["numeric"]) + list(f["categorical"])


def sample_positions(n_rows: int, max_rows: int, seed: int) -> np.ndarray:
    """Sorted row positions of a seeded sample without replacement (all rows if fewer)."""
    if n_rows <= max_rows:
        return np.arange(n_rows)
    rng = np.random.default_rng(seed)
    return np.sort(rng.choice(n_rows, size=max_rows, replace=False))


def build_background(
    model_dir: Path, root: Path, max_rows: int = 500, seed: int = 42
) -> pd.DataFrame:
    """Sample, save (json + parquet) and return the background rows (model features only)."""
    meta_path = model_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    train = load_split(meta, "train", root)
    pos = sample_positions(len(train), max_rows, seed)
    rows = train.iloc[pos][model_features(meta)].reset_index(drop=True)
    parquet = model_dir / PARQUET_NAME
    rows.to_parquet(parquet, index=False)
    record = {
        "purpose": "SHAP background (TRAIN rows only)",
        "seed": seed,
        "max_rows": max_rows,
        "rows": len(pos),
        "train_rows_labelled": len(train),
        "train_file": meta["training_data"]["train"]["file"],
        "train_sha256": meta["training_data"]["train"].get("sha256"),
        "model_sha256": meta["model_sha256"],
        "metadata_sha256": sha256_text(meta_path),  # LF-normalised: same on every OS
        "model_version": meta["version"],
        "features": model_features(meta),
        "row_positions": [int(p) for p in pos],
        "parquet_sha256": sha256_file(parquet),
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (model_dir / JSON_NAME).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return rows


def load_background(model_dir: Path, root: Path | None = None) -> pd.DataFrame:
    """The saved background, checked against the current model and metadata.

    Uses the parquet cache when its hash matches; otherwise rebuilds the rows from TRAIN by
    position (needs ``root`` and the TRAIN file).
    """
    path = model_dir / JSON_NAME
    if not path.exists():
        raise BackgroundError(
            f"{path} not found; build it with `python scripts/explain_models.py --backgrounds`"
        )
    rec = json.loads(path.read_text(encoding="utf-8"))
    meta_path = model_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if rec["model_sha256"] != meta["model_sha256"]:
        raise BackgroundError(f"{path}: built for another model file (model_sha256 differs)")
    if rec["metadata_sha256"] != sha256_text(meta_path):
        raise BackgroundError(f"{path}: built for another metadata.json (sha256 differs)")
    if rec["features"] != model_features(meta):
        raise BackgroundError(f"{path}: feature list differs from the model metadata")
    parquet = model_dir / PARQUET_NAME
    if parquet.exists() and sha256_file(parquet) == rec["parquet_sha256"]:
        return pd.read_parquet(parquet)
    if root is None:
        raise BackgroundError(f"{parquet} missing or changed and no project root to rebuild it")
    train = load_split(meta, "train", root)
    if len(train) != rec["train_rows_labelled"]:
        raise BackgroundError("TRAIN row count differs from the one the background was drawn from")
    return train.iloc[rec["row_positions"]][rec["features"]].reset_index(drop=True)


__all__ = [
    "JSON_NAME",
    "PARQUET_NAME",
    "BackgroundError",
    "build_background",
    "load_background",
    "model_features",
    "sample_positions",
]
