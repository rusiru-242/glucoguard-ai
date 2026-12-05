"""Synthetic Module A processed splits in a temporary project root (no real data needed)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from modules.early_detection.prediction.predictor import harmonised_features
from modules.early_detection.training.data import load_data_config, load_training_config
from modules.early_detection.training.train import LabelResult, train_all
from shared.data_processing.nhanes import load_harmonisation
from shared.data_processing.outputs import write_parquet

TRAIN_CYCLES = ["2011-2012", "2013-2014", "2015-2016", "2017-2018"]
TEST_CYCLE = "2021-2023"


def synthetic_module_a(n: int, cycles: list[str], seed: int) -> pd.DataFrame:
    """Processed-table-like rows with the real feature names and category values."""
    rng = np.random.default_rng(seed)
    age = rng.integers(20, 81, n).astype(float)
    bmi = np.clip(rng.normal(28.5, 6.5, n), 15, 70)
    height = rng.normal(167, 10, n)
    sbp = np.clip(rng.normal(118 + 0.35 * (age - 45), 15, n), 80, 220)
    df = pd.DataFrame(
        {
            "SEQN": np.arange(n, dtype=float) + seed * 1_000_000,
            "cycle": rng.choice(cycles, n),
            "SDMVPSU": rng.integers(1, 3, n).astype(float),
            "SDMVSTRA": rng.integers(1, 15, n).astype(float),
            "WTINT2YR": rng.uniform(5e3, 9e4, n),
            "WTMEC2YR": rng.uniform(5e3, 9e4, n),
            "WTSAF2YR": rng.uniform(5e3, 9e4, n),
            "bp_method": rng.choice(["auscultatory", "oscillometric"], n),
            "RIDAGEYR": age,
            "INDFMPIR": np.round(rng.uniform(0, 5, n), 2),
            "BMXBMI": np.round(bmi, 1),
            "BMXHT": height,
            "BMXWT": bmi * (height / 100) ** 2,
            "BMXWAIST": np.clip(bmi * 2.6 + 23 + rng.normal(0, 6, n), 55, 180),
            "sbp_mean": sbp,
            "dbp_mean": np.clip(sbp * 0.55 + rng.normal(4, 7, n), 40, 120),
            "told_high_bp": rng.choice([0.0, 1.0], n, p=[0.7, 0.3]),
            "on_bp_meds": rng.choice([0.0, 1.0], n, p=[0.8, 0.2]),
            "LBXTC": rng.normal(192, 38, n),
            "LBDHDD": np.clip(rng.normal(54, 15, n), 15, 120),
            "told_high_chol": rng.choice([0.0, 1.0, np.nan], n, p=[0.65, 0.3, 0.05]),
            "LBXSUA": rng.normal(5.4, 1.4, n),
            "LBXSCR": np.clip(rng.normal(0.88, 0.25, n), 0.3, 4),
            "PAD680": rng.integers(0, 1000, n).astype(float),
            "alcohol_past_year": rng.choice([0.0, 1.0], n, p=[0.3, 0.7]),
            "drinks_per_day": rng.integers(0, 6, n).astype(float),
            "RIAGENDR": rng.choice(["male", "female"], n),
            "RIDRETH3": rng.choice(
                [
                    "mexican_american",
                    "other_hispanic",
                    "nh_white",
                    "nh_black",
                    "nh_asian",
                    "other_multi",
                ],
                n,
            ),
            "DMDEDUC2": rng.choice(
                ["lt_9th_grade", "grade_9_11", "high_school", "some_college", "college_grad"], n
            ),
            "smoking_status": rng.choice(["never", "former", "current"], n),
        }
    )
    for col in ["INDFMPIR", "LBXTC", "LBDHDD", "LBXSUA", "BMXWAIST"]:
        df.loc[rng.random(n) < 0.06, col] = np.nan
    df.loc[df["alcohol_past_year"] == 0, "drinks_per_day"] = 0.0
    for col in ["RIAGENDR", "RIDRETH3", "DMDEDUC2", "smoking_status", "bp_method"]:
        df[col] = df[col].astype("string")
    df = harmonised_features(df, load_harmonisation())
    # HbA1c depends on age, BMI and BP so the labels are learnable.
    lin = 5.1 + 0.018 * (age - 45) + 0.035 * (bmi - 28) + 0.004 * (sbp - 120)
    df["LBXGH"] = np.round(lin + rng.normal(0, 0.45, n), 1)
    df["LBXGLU"] = np.where(rng.random(n) < 0.45, np.round(80 + 6 * df["LBXGH"]), np.nan)
    df["elevated_risk"] = (df["LBXGH"] >= 5.7).astype("Int8")
    df["undiagnosed_diabetes"] = (df["LBXGH"] >= 6.5).astype("Int8")
    return df


def make_project(root: Path, n_train: int = 900, n_val: int = 300, n_test: int = 200) -> Path:
    """Write train/val/test parquet files + SPLITS.json under ``root`` like Phase 03 does."""
    data_cfg = load_data_config(load_training_config())
    out_dir = root / data_cfg["output"]["processed_dir"]
    frames = {
        "train": synthetic_module_a(n_train, TRAIN_CYCLES, seed=11),
        "val": synthetic_module_a(n_val, TRAIN_CYCLES, seed=12),
        "test": synthetic_module_a(n_test, [TEST_CYCLE], seed=13),
    }
    splits = {}
    for name, df in frames.items():
        path = out_dir / f"{name}.parquet"
        sha = write_parquet(df, path)
        splits[name] = {
            "file": path.relative_to(root).as_posix(),
            "rows": len(df),
            "sha256": sha,
            "cycles": sorted(df["cycle"].unique()),
        }
    manifest = {
        "module": "early_detection",
        "features": {
            "numeric": list(data_cfg["features"]["numeric"]),
            "categorical": list(data_cfg["features"]["categorical"]),
        },
        "splits": splits,
    }
    mpath = root / data_cfg["output"]["splits_manifest"]
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return root


def small_training_config(models: list[str] | None = None) -> dict[str, Any]:
    """The real training config with a tiny, fast search budget."""
    cfg = copy.deepcopy(load_training_config())
    cfg["search"] = {"method": "random", "n_iter": 2, "n_jobs": 1}
    cfg["cv"] = {"n_splits": 3}
    cfg["calibration"]["n_splits"] = 3
    for name in ("random_forest", "xgboost", "lightgbm"):
        cfg["models"][name]["params"]["n_estimators"] = 25
    if models is not None:
        cfg["models"] = {k: v for k, v in cfg["models"].items() if k in models}
        cfg["selection"]["simplicity_order"] = [
            m for m in cfg["selection"]["simplicity_order"] if m in models
        ]
    cfg["subgroups"]["min_positives"] = 5
    return cfg


@pytest.fixture(scope="session")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_project(tmp_path_factory.mktemp("module_a_project"))


@pytest.fixture(scope="session")
def trained(project: Path) -> tuple[Path, dict[str, Any], list[LabelResult]]:
    """Train every model once (tiny budget) and save artifacts under ``project``."""
    cfg = small_training_config()
    results = train_all(cfg, project)
    return project, cfg, results


@pytest.fixture(scope="session")
def models_dir(trained: tuple[Path, dict[str, Any], list[LabelResult]]) -> Path:
    root, cfg, _ = trained
    return root / cfg["output"]["models_dir"]
