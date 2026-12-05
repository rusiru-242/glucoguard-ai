"""Module B training data: TRAIN / VALIDATION per complication, with a hard test-set guard.

Phase 05 never loads a test split: the 2017-2018 cycle for the NHANES 2011-2018 datasets and
the stratified test split for neuropathy (1999-2004). ``load_split`` refuses ``"test"``, any
path that is a test file in SPLITS.json, and (for cycle-split datasets) any table containing
a test cycle. Split files must match their SPLITS.json hash.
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
    """Raised when Phase 05 code tries to read a held-out test split."""

    __test__ = False  # not a pytest test class


class DataIntegrityError(RuntimeError):
    """Raised when a split file does not match the hash recorded in SPLITS.json."""


class FeatureBudgetError(ValueError):
    """Raised when a label has more features than its events-per-variable budget."""


def load_module_config(path: Path | str | None = None) -> dict[str, Any]:
    return load_config(path if path is not None else "module_b.yaml")


def load_manifest(cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    path = root / cfg["output"]["splits_manifest"]
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def _test_paths(manifest: dict[str, Any], root: Path) -> set[Path]:
    out = set()
    for comp in manifest["complications"].values():
        entry = comp["splits"].get("test")
        if entry:
            out.add((root / entry["file"]).resolve())
    return out


def assert_not_test(path: Path, manifest: dict[str, Any], root: Path) -> None:
    if Path(path).resolve() in _test_paths(manifest, root):
        raise TestSetAccessError(f"{path} is a held-out test split; it is evaluated in Phase 07")


def assert_no_test_cycles(df: pd.DataFrame, comp_cfg: dict[str, Any]) -> None:
    split = comp_cfg["split"]
    if split.get("type") != "cycle":
        return
    test_cycles = set(split["test_cycles"])
    if "cycle" in df.columns and test_cycles & set(df["cycle"].astype(str)):
        raise TestSetAccessError(f"data contains held-out test cycle(s) {sorted(test_cycles)}")


def load_split(
    complication: str,
    name: str,
    cfg: dict[str, Any],
    root: Path,
    manifest: dict[str, Any] | None = None,
    verify_hash: bool = True,
) -> pd.DataFrame:
    """Read ``train`` or ``val`` of one complication dataset; ``test`` raises."""
    if name not in ALLOWED_SPLITS:
        raise TestSetAccessError(
            f"split {name!r} is not available in Phase 05 (allowed: {ALLOWED_SPLITS})"
        )
    manifest = manifest if manifest is not None else load_manifest(cfg, root)
    entry = manifest["complications"][complication]["splits"][name]
    path = root / entry["file"]
    assert_not_test(path, manifest, root)
    if verify_hash and sha256_file(path) != entry["sha256"]:
        raise DataIntegrityError(
            f"{entry['file']} does not match SPLITS.json; rebuild with scripts/build_datasets.py"
        )
    df = pd.read_parquet(path)
    assert_no_test_cycles(df, cfg["complications"][complication])
    return df


def classifier_data_config(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    """Config for one classifier in the shape the Phase 03 FeatureSpec / preprocessor expect.

    Features come from the pre-registered ``modelling.classifiers.<name>``; forbidden columns
    and patterns from the dataset definition ``complications.<name>``.
    """
    clf = cfg["modelling"]["classifiers"][name]
    return {
        "features": copy.deepcopy(clf["features"]),
        "forbidden": copy.deepcopy(cfg["complications"][dataset_name(cfg, name)]["forbidden"]),
        "preprocessing": copy.deepcopy(cfg.get("preprocessing", {})),
    }


def dataset_name(cfg: dict[str, Any], name: str) -> str:
    """Dataset a classifier is trained on (``dataset`` key; defaults to the classifier name)."""
    return str(cfg["modelling"]["classifiers"][name].get("dataset", name))


def feature_spec(data_cfg: dict[str, Any]) -> FeatureSpec:
    spec = FeatureSpec.from_config(data_cfg)
    spec.check()
    return spec


def feature_budget(train_positives: int, cfg: dict[str, Any]) -> int:
    return int(train_positives // int(cfg["modelling"]["feature_budget"]["events_per_variable"]))


def check_feature_budget(spec: FeatureSpec, train_positives: int, cfg: dict[str, Any]) -> int:
    """Raise if the label has more (pre-one-hot) features than train positives / EPV."""
    budget = feature_budget(train_positives, cfg)
    if len(spec.all) > budget:
        raise FeatureBudgetError(
            f"{len(spec.all)} features > budget {budget} ({train_positives} train positives / "
            f"{cfg['modelling']['feature_budget']['events_per_variable']})"
        )
    return budget


@dataclass
class LabelData:
    X: pd.DataFrame
    y: np.ndarray
    frame: pd.DataFrame


def label_data(df: pd.DataFrame, spec: FeatureSpec, label: str) -> LabelData:
    keep = df[label].notna()
    frame = df.loc[keep].reset_index(drop=True)
    X = make_feature_matrix(frame, spec)
    y = frame[label].astype(int).to_numpy()
    return LabelData(X, y, frame)


__all__ = [
    "ALLOWED_SPLITS",
    "DataIntegrityError",
    "FeatureBudgetError",
    "LabelData",
    "TestSetAccessError",
    "assert_no_test_cycles",
    "assert_not_test",
    "check_feature_budget",
    "classifier_data_config",
    "dataset_name",
    "feature_budget",
    "feature_spec",
    "label_data",
    "load_manifest",
    "load_module_config",
    "load_split",
]
