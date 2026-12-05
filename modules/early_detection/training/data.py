"""Module A training data: TRAIN / VALIDATION loading with a hard test-set guard.

Phase 04 tunes, calibrates and selects models on train + validation only. The held-out test
split (2021-2023) is evaluated once, in Phase 07. ``load_split`` refuses to read it, and any
table containing a test cycle is rejected, so test data cannot enter training by accident.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from shared.data_processing.features import FeatureSpec, make_feature_matrix
from shared.utilities.config import load_config
from shared.utilities.download import sha256_file

ALLOWED_SPLITS = ("train", "val")


class TestSetAccessError(RuntimeError):
    """Raised when Phase 04 code tries to read the held-out test split."""

    __test__ = False  # not a pytest test class


class DataIntegrityError(RuntimeError):
    """Raised when a split file does not match the hash recorded in SPLITS.json."""


def load_training_config(path: Path | str | None = None) -> dict[str, Any]:
    return load_config(path if path is not None else "module_a_training.yaml")


def load_data_config(train_cfg: dict[str, Any]) -> dict[str, Any]:
    return load_config(train_cfg.get("data_config", "module_a.yaml"))


def load_manifest(data_cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    path = root / data_cfg["output"]["splits_manifest"]
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def _test_paths(manifest: dict[str, Any], root: Path) -> set[Path]:
    entry = manifest["splits"].get("test")
    return {(root / entry["file"]).resolve()} if entry else set()


def assert_not_test(path: Path, manifest: dict[str, Any], root: Path) -> None:
    if Path(path).resolve() in _test_paths(manifest, root):
        raise TestSetAccessError(
            f"{path} is the held-out test split; it is evaluated only in Phase 07"
        )


def assert_no_test_cycles(df: pd.DataFrame, data_cfg: dict[str, Any]) -> None:
    test_cycles = set(data_cfg["split"]["test_cycles"])
    if "cycle" in df.columns and test_cycles & set(df["cycle"].astype(str)):
        raise TestSetAccessError(f"data contains held-out test cycle(s) {sorted(test_cycles)}")


def load_split(
    name: str,
    data_cfg: dict[str, Any],
    root: Path,
    manifest: dict[str, Any] | None = None,
    verify_hash: bool = True,
) -> pd.DataFrame:
    """Read the ``train`` or ``val`` split. ``test`` raises :class:`TestSetAccessError`."""
    if name not in ALLOWED_SPLITS:
        raise TestSetAccessError(
            f"split {name!r} is not available in Phase 04 (allowed: {ALLOWED_SPLITS})"
        )
    manifest = manifest if manifest is not None else load_manifest(data_cfg, root)
    entry = manifest["splits"][name]
    path = root / entry["file"]
    assert_not_test(path, manifest, root)
    if verify_hash and sha256_file(path) != entry["sha256"]:
        raise DataIntegrityError(
            f"{entry['file']} does not match SPLITS.json; rebuild with scripts/build_datasets.py"
        )
    df = pd.read_parquet(path)
    assert_no_test_cycles(df, data_cfg)
    return df


def effective_data_config(data_cfg: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    """Data config whose feature lists are the ones actually stored (SPLITS.json)."""
    cfg = copy.deepcopy(data_cfg)
    cfg["features"] = {
        "numeric": list(manifest["features"]["numeric"]),
        "categorical": list(manifest["features"]["categorical"]),
    }
    return cfg


def feature_spec(data_cfg: dict[str, Any]) -> FeatureSpec:
    """Module A feature set; raises LeakageError if a label-generating variable is listed."""
    spec = FeatureSpec.from_config(data_cfg)
    spec.check()
    return spec


@dataclass
class LabelData:
    X: pd.DataFrame
    y: np.ndarray
    weights: np.ndarray
    frame: pd.DataFrame  # the full split (design + subgroup columns), same row order


def label_data(df: pd.DataFrame, spec: FeatureSpec, label: str, weight_column: str) -> LabelData:
    """Rows with a determinable label; features, 0/1 target and raw survey weights."""
    keep = df[label].notna()
    frame = df.loc[keep].reset_index(drop=True)
    X = make_feature_matrix(frame, spec)
    y = frame[label].astype(int).to_numpy()
    w = pd.to_numeric(frame[weight_column], errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(w).all() or (w <= 0).any():
        raise ValueError(f"{weight_column} must be positive for every labelled row")
    return LabelData(X, y, w, frame)


def normalise_weights(w: np.ndarray) -> np.ndarray:
    """Rescale to mean 1 (keeps hyperparameters such as min_child_weight on the same scale)."""
    return w / w.mean()


__all__ = [
    "ALLOWED_SPLITS",
    "DataIntegrityError",
    "LabelData",
    "TestSetAccessError",
    "assert_no_test_cycles",
    "assert_not_test",
    "effective_data_config",
    "feature_spec",
    "label_data",
    "load_data_config",
    "load_manifest",
    "load_split",
    "load_training_config",
    "normalise_weights",
]
