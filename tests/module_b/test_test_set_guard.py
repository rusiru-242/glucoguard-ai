"""Module B test splits (2017-2018 cycle; neuropathy test split) are never loaded in Phase 05."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pandas as pd
import pytest

from modules.complication_intelligence.cardiovascular.survival.train import train_survival
from modules.complication_intelligence.training import data as data_mod
from modules.complication_intelligence.training.data import (
    DataIntegrityError,
    TestSetAccessError,
    assert_not_test,
    load_manifest,
    load_module_config,
    load_split,
)
from modules.complication_intelligence.training.train import train_classifiers
from tests.module_b.conftest import DATASETS, make_project, small_config


@pytest.mark.parametrize("name", DATASETS)
def test_loading_test_split_is_refused(project: Path, name: str) -> None:
    with pytest.raises(TestSetAccessError):
        load_split(name, "test", load_module_config(), project)


def test_unknown_split_is_refused(project: Path) -> None:
    with pytest.raises(TestSetAccessError):
        load_split("kidney", "holdout", load_module_config(), project)


@pytest.mark.parametrize("name", DATASETS)
def test_test_file_path_is_refused(project: Path, name: str) -> None:
    manifest = load_manifest(load_module_config(), project)
    path = project / manifest["complications"][name]["splits"]["test"]["file"]
    with pytest.raises(TestSetAccessError):
        assert_not_test(path, manifest, project)


def test_manifest_pointing_val_at_any_test_file_is_refused(project: Path) -> None:
    cfg = load_module_config()
    manifest = copy.deepcopy(load_manifest(cfg, project))
    # the kidney val entry points at the neuropathy test file: still refused
    manifest["complications"]["kidney"]["splits"]["val"] = dict(
        manifest["complications"]["neuropathy"]["splits"]["test"]
    )
    with pytest.raises(TestSetAccessError):
        load_split("kidney", "val", cfg, project, manifest)


def test_split_containing_test_cycle_is_refused(tmp_path: Path) -> None:
    root = make_project(tmp_path, n_train=60, n_val=30, n_test=20)
    cfg = load_module_config()
    manifest = load_manifest(cfg, root)
    path = root / manifest["complications"]["eye"]["splits"]["train"]["file"]
    df = pd.read_parquet(path)
    df.loc[0, "cycle"] = "2017-2018"
    df.to_parquet(path, index=False)
    with pytest.raises(TestSetAccessError):
        load_split("eye", "train", cfg, root, manifest, verify_hash=False)


def test_split_with_wrong_hash_is_refused(tmp_path: Path) -> None:
    root = make_project(tmp_path, n_train=60, n_val=30, n_test=20)
    cfg = load_module_config()
    manifest = load_manifest(cfg, root)
    splits = manifest["complications"]["kidney"]["splits"]
    shutil.copy(root / splits["train"]["file"], root / splits["val"]["file"])
    with pytest.raises(DataIntegrityError):
        load_split("kidney", "val", cfg, root, manifest)


def test_training_never_reads_a_test_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_project(tmp_path, n_train=500, n_val=250, n_test=50)
    read: list[str] = []
    real = pd.read_parquet

    def spy(path: object, *args: object, **kwargs: object) -> pd.DataFrame:
        p = Path(str(path))
        read.append(f"{p.parent.name}/{p.name}")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(data_mod.pd, "read_parquet", spy)
    cfg = small_config()
    cfg["modelling"]["candidates"] = ["logistic_regression"]
    train_classifiers(cfg, root, ["neuropathy"])
    train_survival(cfg, root)
    assert read and not any(r.endswith("test.parquet") for r in read)
    assert set(read) == {
        "neuropathy/train.parquet",
        "neuropathy/val.parquet",
        "cardiovascular_survival/train.parquet",
        "cardiovascular_survival/val.parquet",
    }
