"""Module C training data: TRAIN / VALIDATION encounters with a hard test-set guard.

Phase 06 never loads the patient-grouped test split. ``load_split`` refuses ``"test"`` and any
path that is the test file in SPLITS.json, and split files must match their SPLITS.json hash.
No patient is in two splits (asserted when the splits were built in Phase 03).

``patient_nbr`` is kept beside the feature matrix as the grouping vector only; it is forbidden
as a model input.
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
    """Raised when Phase 06 code tries to read the held-out test split."""

    __test__ = False  # not a pytest test class


class DataIntegrityError(RuntimeError):
    """Raised when a split file does not match the hash recorded in SPLITS.json."""


def load_training_config(path: Path | str | None = None) -> dict[str, Any]:
    return load_config(path if path is not None else "module_c_training.yaml")


def load_data_config(train_cfg: dict[str, Any]) -> dict[str, Any]:
    return load_config(train_cfg["data_config"])


def load_manifest(data_cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    path = root / data_cfg["output"]["splits_manifest"]
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def assert_not_test(path: Path, manifest: dict[str, Any], root: Path) -> None:
    test = manifest["splits"].get("test")
    if test and Path(path).resolve() == (root / test["file"]).resolve():
        raise TestSetAccessError(f"{path} is the held-out test split; it is evaluated in Phase 07")


def load_split(
    name: str,
    data_cfg: dict[str, Any],
    root: Path,
    manifest: dict[str, Any] | None = None,
    verify_hash: bool = True,
) -> pd.DataFrame:
    """Read ``train`` or ``val``; ``test`` (or a manifest pointing at the test file) raises."""
    if name not in ALLOWED_SPLITS:
        raise TestSetAccessError(
            f"split {name!r} is not available in Phase 06 (allowed: {ALLOWED_SPLITS})"
        )
    manifest = manifest if manifest is not None else load_manifest(data_cfg, root)
    entry = manifest["splits"][name]
    path = root / entry["file"]
    assert_not_test(path, manifest, root)
    if verify_hash and sha256_file(path) != entry["sha256"]:
        raise DataIntegrityError(
            f"{entry['file']} does not match SPLITS.json; rebuild with scripts/build_datasets.py"
        )
    return pd.read_parquet(path)


def data_spec_config(data_cfg: dict[str, Any], drop: list[str] | None = None) -> dict[str, Any]:
    """Feature/forbidden/preprocessing config for the shared preprocessor, minus ``drop``."""
    drop = list(drop or [])
    feats = data_cfg["features"]
    return {
        "features": {
            "numeric": [c for c in feats["numeric"] if c not in drop],
            "categorical": [c for c in feats["categorical"] if c not in drop],
        },
        "forbidden": copy.deepcopy(data_cfg["forbidden"]),
        "preprocessing": copy.deepcopy(data_cfg.get("preprocessing", {})),
    }


def feature_spec(spec_cfg: dict[str, Any]) -> FeatureSpec:
    """Raises LeakageError if an identifier or the label is listed as a feature."""
    spec = FeatureSpec.from_config(spec_cfg)
    spec.check()
    return spec


@dataclass
class LabelData:
    X: pd.DataFrame
    y: np.ndarray
    groups: np.ndarray  # patient_nbr: CV / bootstrap grouping only, never a feature
    frame: pd.DataFrame


def label_data(df: pd.DataFrame, spec: FeatureSpec, label: str, group_col: str) -> LabelData:
    frame = df.loc[df[label].notna()].reset_index(drop=True)
    X = make_feature_matrix(frame, spec)
    if group_col in X.columns:  # pragma: no cover - make_feature_matrix already refuses it
        raise ValueError(f"{group_col} must not be a feature")
    return LabelData(X, frame[label].astype(int).to_numpy(), frame[group_col].to_numpy(), frame)


def first_encounters(
    df: pd.DataFrame, group_col: str, order_col: str = "encounter_id"
) -> pd.DataFrame:
    """Each patient's first encounter (lowest ``encounter_id``)."""
    first = df.groupby(group_col)[order_col].transform("min")
    return df.loc[df[order_col] == first].reset_index(drop=True)


__all__ = [
    "ALLOWED_SPLITS",
    "DataIntegrityError",
    "LabelData",
    "TestSetAccessError",
    "assert_not_test",
    "data_spec_config",
    "feature_spec",
    "first_encounters",
    "label_data",
    "load_data_config",
    "load_manifest",
    "load_split",
    "load_training_config",
]
