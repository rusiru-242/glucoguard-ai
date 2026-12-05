"""Synthetic Module B processed splits in a temporary project root (no real data needed)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from modules.complication_intelligence.training.data import load_module_config
from shared.data_processing.outputs import write_parquet

NHANES_TRAIN = ["2011-2012", "2013-2014", "2015-2016"]
NHANES_TEST = ["2017-2018"]
NEURO_CYCLES = ["1999-2000", "2001-2002", "2003-2004"]
RACE3 = ["mexican_american", "other_hispanic", "nh_white", "nh_black", "nh_asian", "other_multi"]
RACE1 = {"nh_asian": "other_multi"}
DATASETS = ["kidney", "cardiovascular", "eye", "neuropathy", "cardiovascular_survival"]


def _logit(x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-x))


def synthetic_module_b(
    n: int, cycles: list[str], seed: int, age_top_code: int = 80
) -> pd.DataFrame:
    """Diagnosed-diabetes rows with the real column names, categories and learnable labels.

    ``age_top_code``: NHANES top-codes age at 80 (2011+) and 85 (1999-2004).
    """
    rng = np.random.default_rng(seed)
    age = rng.integers(20, age_top_code + 1, n).astype(float)
    duration = np.clip(rng.gamma(2.0, 5.0, n), 0, age - 10)
    a1c = np.round(np.clip(rng.normal(7.3, 1.5, n), 4.5, 15), 1)
    sbp = np.clip(rng.normal(125 + 0.3 * (age - 55), 17, n), 85, 220)
    race = rng.choice(RACE3, n)
    df = pd.DataFrame(
        {
            "SEQN": np.arange(n, dtype=float) + seed * 1_000_000,
            "cycle": rng.choice(cycles, n),
            "SDMVPSU": rng.integers(1, 3, n).astype(float),
            "SDMVSTRA": rng.integers(1, 15, n).astype(float),
            "WTINT2YR": rng.uniform(5e3, 9e4, n),
            "WTMEC2YR": rng.uniform(5e3, 9e4, n),
            "bp_method": "auscultatory",
            "RIDAGEYR": age,
            "INDFMPIR": np.round(rng.uniform(0, 5, n), 2),
            "BMXBMI": np.round(np.clip(rng.normal(32, 7, n), 16, 70), 1),
            "BMXWAIST": np.clip(rng.normal(108, 16, n), 60, 180),
            "sbp_mean": sbp,
            "dbp_mean": np.clip(sbp * 0.5 + rng.normal(8, 8, n), 40, 120),
            "hypertension": rng.choice([0.0, 1.0], n, p=[0.25, 0.75]),
            "told_high_bp": rng.choice([0.0, 1.0], n, p=[0.35, 0.65]),
            "on_bp_meds": rng.choice([0.0, 1.0], n, p=[0.45, 0.55]),
            "LBXGH": a1c,
            "diabetes_duration": duration,
            "LBXTC": rng.normal(185, 42, n),
            "LBDHDD": np.clip(rng.normal(47, 13, n), 15, 120),
            "LBXSUA": rng.normal(5.6, 1.5, n),
            "LBXSBU": np.clip(rng.normal(16 + 0.1 * (age - 55), 6, n), 3, 80),
            "cvd_history": rng.choice([0.0, 1.0], n, p=[0.72, 0.28]),
            "RIAGENDR": rng.choice(["male", "female"], n),
            "RIDRETH3": race,
            "RIDRETH1": [RACE1.get(r, r) for r in race],
            "smoking_status": rng.choice(["never", "former", "current"], n),
            "diabetes_treatment": rng.choice(
                ["none", "pills_only", "insulin_only", "insulin_and_pills"], n
            ),
        }
    )
    for col in ["INDFMPIR", "LBXTC", "LBDHDD", "LBXSUA", "LBXSBU", "BMXWAIST"]:
        df.loc[rng.random(n) < 0.05, col] = np.nan
    for col in ["RIAGENDR", "RIDRETH3", "RIDRETH1", "smoking_status", "diabetes_treatment"]:
        df[col] = df[col].astype("string")
    z = (age - 55) / 15
    risk = {
        "kidney_disease": -0.8 + 0.9 * z + 0.3 * (a1c - 7.3) + 0.03 * (sbp - 125),
        "cvd_any": -1.2 + 1.0 * z + 0.4 * (df["RIAGENDR"] == "male").to_numpy(),
        "retinopathy": -1.4 + 0.08 * duration + 0.3 * (a1c - 7.3),
        "peripheral_neuropathy": -1.0 + 0.8 * z + 0.06 * duration,
    }
    for label, lin in risk.items():
        df[label] = pd.Series(rng.random(n) < _logit(np.asarray(lin, dtype=float))).astype("Int8")
    df["kidney_disease_criterion"] = "synthetic"
    df["URDACT"] = rng.uniform(1, 300, n)
    hazard = 0.002 * np.exp(0.9 * z + 0.6 * df["cvd_history"].to_numpy())
    t_event = rng.exponential(1 / hazard)
    t_cens = rng.uniform(24, 110, n)
    df["followup_months"] = np.ceil(np.minimum(t_event, t_cens))
    df["cv_death"] = (t_event <= t_cens).astype(float)
    return df


def _frames(seed: int, n_train: int, n_val: int, n_test: int) -> dict[str, dict[str, pd.DataFrame]]:
    out = {}
    for k, name in enumerate(DATASETS):
        train_cycles = NEURO_CYCLES if name == "neuropathy" else NHANES_TRAIN
        test_cycles = NEURO_CYCLES if name == "neuropathy" else NHANES_TEST
        s = seed + 10 * k
        top = 85 if name == "neuropathy" else 80
        out[name] = {
            "train": synthetic_module_b(n_train, train_cycles, s + 1, top),
            "val": synthetic_module_b(n_val, train_cycles, s + 2, top),
            "test": synthetic_module_b(n_test, test_cycles, s + 3, top),
        }
    return out


def make_project(
    root: Path, n_train: int = 1000, n_val: int = 400, n_test: int = 150, seed: int = 100
) -> Path:
    """Write <dataset>/{train,val,test}.parquet + SPLITS.json under ``root`` like Phase 03."""
    cfg = load_module_config()
    processed = root / cfg["output"]["processed_dir"]
    manifest: dict[str, Any] = {"module": "complications", "complications": {}}
    for name, splits in _frames(seed, n_train, n_val, n_test).items():
        entry: dict[str, Any] = {"splits": {}}
        for split, df in splits.items():
            path = processed / name / f"{split}.parquet"
            sha = write_parquet(df, path)
            entry["splits"][split] = {
                "file": path.relative_to(root).as_posix(),
                "rows": len(df),
                "sha256": sha,
            }
        manifest["complications"][name] = entry
    mpath = root / cfg["output"]["splits_manifest"]
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return root


def small_config() -> dict[str, Any]:
    """The real config (features, forbidden lists, rules) with a tiny, fast budget."""
    cfg = copy.deepcopy(load_module_config())
    m = cfg["modelling"]
    m["search"] = {"n_iter": 2, "n_jobs": 1}
    m["cv"] = {"n_splits": 3, "n_repeats": 1}
    m["calibration"]["n_splits"] = 3
    m["bootstrap"]["n"] = 50
    for name in ("lightgbm", "xgboost"):
        m["models"][name]["params"]["n_estimators"] = 60
    m["survival"]["penalizer_grid"] = [0.1]
    m["survival"]["cv_folds"] = 3
    return cfg


@pytest.fixture(scope="session")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_project(tmp_path_factory.mktemp("module_b_project"))


@pytest.fixture(scope="session")
def trained(project: Path) -> tuple[Path, dict[str, Any], list[Any], Any]:
    """Train every classifier + the survival model once (tiny budget) under ``project``."""
    from modules.complication_intelligence.cardiovascular.survival.train import train_survival
    from modules.complication_intelligence.training.train import train_classifiers

    cfg = small_config()
    results = train_classifiers(cfg, project)
    survival = train_survival(cfg, project)
    return project, cfg, results, survival


@pytest.fixture(scope="session")
def models_dir(trained: tuple[Path, dict[str, Any], list[Any], Any]) -> Path:
    root, cfg, _, _ = trained
    return root / cfg["modelling"]["output"]["models_dir"]
