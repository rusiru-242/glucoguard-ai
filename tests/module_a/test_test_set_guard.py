"""The 2021-2023 test split must never be loaded in Phase 04."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pandas as pd
import pytest

from modules.early_detection.training import data as data_mod
from modules.early_detection.training.data import (
    DataIntegrityError,
    TestSetAccessError,
    assert_not_test,
    feature_spec,
    load_data_config,
    load_manifest,
    load_split,
    load_training_config,
)
from modules.early_detection.training.train import train_all
from shared.data_processing.features import LeakageError
from tests.module_a.conftest import make_project, small_training_config


def _cfg() -> dict:
    return load_data_config(load_training_config())


def test_loading_test_split_is_refused(project: Path) -> None:
    with pytest.raises(TestSetAccessError):
        load_split("test", _cfg(), project)


def test_unknown_split_is_refused(project: Path) -> None:
    with pytest.raises(TestSetAccessError):
        load_split("holdout", _cfg(), project)


def test_test_file_path_is_refused(project: Path) -> None:
    cfg = _cfg()
    manifest = load_manifest(cfg, project)
    with pytest.raises(TestSetAccessError):
        assert_not_test(project / manifest["splits"]["test"]["file"], manifest, project)


def test_manifest_pointing_val_at_test_file_is_refused(project: Path) -> None:
    cfg = _cfg()
    manifest = copy.deepcopy(load_manifest(cfg, project))
    manifest["splits"]["val"] = dict(manifest["splits"]["test"])
    with pytest.raises(TestSetAccessError):
        load_split("val", cfg, project, manifest)


def test_split_containing_test_cycle_is_refused(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    cfg = _cfg()
    manifest = load_manifest(cfg, root)
    path = root / manifest["splits"]["train"]["file"]
    df = pd.read_parquet(path)
    df.loc[0, "cycle"] = "2021-2023"
    df.to_parquet(path, index=False)
    with pytest.raises(TestSetAccessError):
        load_split("train", cfg, root, manifest, verify_hash=False)


def test_split_with_wrong_hash_is_refused(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    cfg = _cfg()
    manifest = load_manifest(cfg, root)
    path = root / manifest["splits"]["val"]["file"]
    shutil.copy(root / manifest["splits"]["train"]["file"], path)
    with pytest.raises(DataIntegrityError):
        load_split("val", cfg, root, manifest)


def test_training_never_reads_the_test_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_project(tmp_path)
    read: list[str] = []
    real = pd.read_parquet

    def spy(path: object, *args: object, **kwargs: object) -> pd.DataFrame:
        read.append(Path(str(path)).name)
        return real(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(data_mod.pd, "read_parquet", spy)
    cfg = small_training_config(models=["logistic_regression"])
    train_all(cfg, root, labels=["elevated_risk"])
    assert read and "test.parquet" not in read
    assert set(read) == {"train.parquet", "val.parquet"}


def test_feature_set_excludes_label_generating_variables() -> None:
    cfg = _cfg()
    spec = feature_spec(cfg)
    banned = {"LBXGH", "LBXGLU", "LBXSGL", "DIQ010", "LBXTLG", "LBDLDL", "WTMEC2YR", "SEQN"}
    assert not banned & set(spec.all)
    bad = copy.deepcopy(cfg)
    bad["features"]["numeric"].append("LBXGH")
    with pytest.raises(LeakageError):
        feature_spec(bad)
