"""The Module C test split must never be loaded in Phase 06."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pandas as pd
import pytest

from modules.hospital_outcome.training import data as data_mod
from modules.hospital_outcome.training.data import (
    DataIntegrityError,
    TestSetAccessError,
    assert_not_test,
    load_data_config,
    load_manifest,
    load_split,
    load_training_config,
)
from modules.hospital_outcome.training.train import train_all
from tests.module_c.conftest import make_project, small_config


def _cfg() -> dict:
    return load_data_config(load_training_config())


def test_loading_test_split_is_refused(project: Path) -> None:
    with pytest.raises(TestSetAccessError):
        load_split("test", _cfg(), project)


def test_unknown_split_is_refused(project: Path) -> None:
    with pytest.raises(TestSetAccessError):
        load_split("holdout", _cfg(), project)


def test_test_file_path_is_refused(project: Path) -> None:
    manifest = load_manifest(_cfg(), project)
    with pytest.raises(TestSetAccessError):
        assert_not_test(project / manifest["splits"]["test"]["file"], manifest, project)


def test_manifest_pointing_val_at_test_file_is_refused(project: Path) -> None:
    cfg = _cfg()
    manifest = copy.deepcopy(load_manifest(cfg, project))
    manifest["splits"]["val"] = dict(manifest["splits"]["test"])
    with pytest.raises(TestSetAccessError):
        load_split("val", cfg, project, manifest)


def test_split_with_wrong_hash_is_refused(tmp_path: Path) -> None:
    root = make_project(tmp_path, n_train=50, n_val=30, n_test=20)
    cfg = _cfg()
    manifest = load_manifest(cfg, root)
    shutil.copy(
        root / manifest["splits"]["train"]["file"], root / manifest["splits"]["val"]["file"]
    )
    with pytest.raises(DataIntegrityError):
        load_split("val", cfg, root, manifest)


def test_training_never_reads_the_test_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_project(tmp_path, n_train=500, n_val=250, n_test=60)
    read: list[str] = []
    real = pd.read_parquet

    def spy(path: object, *args: object, **kwargs: object) -> pd.DataFrame:
        read.append(Path(str(path)).name)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(data_mod.pd, "read_parquet", spy)
    cfg = small_config(["logistic_regression"])
    cfg["sensitivity_analyses"] = {}
    train_all(cfg, root)
    assert read and "test.parquet" not in read
    assert set(read) == {"train.parquet", "val.parquet"}
