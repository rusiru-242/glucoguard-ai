"""Synthetic Module C processed splits + IDS_mapping in a temporary project root."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from modules.hospital_outcome.training.data import load_data_config, load_training_config
from shared.data_processing.outputs import write_parquet

ADMISSION_TYPE = {1: "Emergency", 2: "Urgent", 3: "Elective", 6: "NULL"}
DISCHARGE = {
    1: "Discharged to home",
    3: "Discharged/transferred to SNF",
    6: "Discharged/transferred to home with home health service",
    7: "Left AMA",
    11: "Expired",
    13: "Hospice / home",
    14: "Hospice / medical facility",
    19: "Expired at home. Medicaid only, hospice.",
    20: "Expired in a medical facility. Medicaid only, hospice.",
    21: "Expired, place unknown. Medicaid only, hospice.",
}
ADMISSION_SOURCE = {1: "Physician Referral", 4: "Transfer from a hospital", 7: "Emergency Room"}
GROUPS = [
    "circulatory",
    "respiratory",
    "digestive",
    "diabetes",
    "injury",
    "musculoskeletal",
    "genitourinary",
    "neoplasms",
    "other",
]


def ids_mapping_text() -> str:
    parts = []
    for header, table in (
        ("admission_type_id", ADMISSION_TYPE),
        ("discharge_disposition_id", DISCHARGE),
        ("admission_source_id", ADMISSION_SOURCE),
    ):
        parts.append(f"{header},description")
        parts += [f'{k},"{v}"' if "," in v else f"{k},{v}" for k, v in table.items()]
        parts.append(",")
    return "\n".join(parts) + "\n"


def synthetic_encounters(n_patients: int, seed: int, first_patient: int) -> pd.DataFrame:
    """Encounters with the Phase 03 column names; several encounters for some patients."""
    rng = np.random.default_rng(seed)
    per = rng.choice([1, 1, 1, 2, 3], n_patients)
    pats = np.repeat(np.arange(first_patient, first_patient + n_patients), per)
    n = len(pats)
    inpatient = rng.poisson(0.6, n)
    emergency = rng.poisson(0.2, n)
    outpatient = rng.poisson(0.4, n)
    discharge = rng.choice([DISCHARGE[k] for k in (1, 3, 6, 7)], n, p=[0.6, 0.2, 0.15, 0.05])
    lin = (
        -2.4
        + 0.45 * inpatient
        + 0.2 * emergency
        + 0.5 * (discharge == DISCHARGE[3])
        + 0.04 * rng.normal(0, 5, n)
    )
    df = pd.DataFrame(
        {
            "encounter_id": seed * 10_000_000 + np.arange(n) * 7 + 1,
            "patient_nbr": pats,
            "age_ordinal": rng.choice(np.arange(2, 10), n),
            "time_in_hospital": rng.integers(1, 15, n),
            "num_lab_procedures": rng.integers(1, 100, n),
            "num_procedures": rng.integers(0, 7, n),
            "num_medications": rng.integers(1, 50, n),
            "number_outpatient": outpatient,
            "number_emergency": emergency,
            "number_inpatient": inpatient,
            "number_diagnoses": rng.integers(1, 17, n),
            "n_meds_used": rng.integers(0, 4, n),
            "race": rng.choice(["Caucasian", "AfricanAmerican", "Hispanic", "Missing"], n),
            "gender": rng.choice(["Female", "Male"], n),
            "admission_type": rng.choice(list(ADMISSION_TYPE.values()), n),
            "discharge_disposition": discharge,
            "admission_source": rng.choice(list(ADMISSION_SOURCE.values()), n),
            "payer_code": rng.choice(["MC", "HM", "Missing"], n),
            "medical_specialty": rng.choice(["InternalMedicine", "Cardiology", "Missing"], n),
            "diag_1_group": rng.choice(GROUPS, n),
            "diag_2_group": rng.choice(GROUPS, n),
            "diag_3_group": rng.choice(GROUPS, n),
            "max_glu_serum": rng.choice(
                ["None", "Norm", ">200", ">300"], n, p=[0.9, 0.05, 0.03, 0.02]
            ),
            "A1Cresult": rng.choice(["None", "Norm", ">7", ">8"], n, p=[0.8, 0.08, 0.06, 0.06]),
            "insulin": rng.choice(["No", "Steady", "Up", "Down"], n),
            "metformin": rng.choice(["No", "Steady", "Up", "Down"], n, p=[0.8, 0.16, 0.02, 0.02]),
            "change": rng.choice(["No", "Ch"], n),
            "diabetesMed": rng.choice(["Yes", "No"], n, p=[0.78, 0.22]),
        }
    )
    df["n_meds_up"] = (df["insulin"] == "Up").astype(int) + (df["metformin"] == "Up").astype(int)
    df["n_meds_down"] = (df["insulin"] == "Down").astype(int) + (df["metformin"] == "Down").astype(
        int
    )
    df["n_meds_changed"] = df["n_meds_up"] + df["n_meds_down"]
    df["n_meds_used"] = np.maximum(df["n_meds_used"], df["n_meds_changed"])
    df["total_prior_visits"] = outpatient + emergency + inpatient
    y = rng.random(n) < 1 / (1 + np.exp(-lin))
    df["readmit_30d"] = pd.Series(y.astype(int)).astype("Int8")
    df["readmitted"] = np.where(y, "<30", rng.choice([">30", "NO"], n))
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    return df.sort_values("encounter_id").reset_index(drop=True)


def make_project(root: Path, n_train: int = 900, n_val: int = 350, n_test: int = 150) -> Path:
    data_cfg = load_data_config(load_training_config())
    out_dir = root / data_cfg["output"]["processed_dir"]
    frames = {
        "train": synthetic_encounters(n_train, 1, 1_000),
        "val": synthetic_encounters(n_val, 2, 100_000),
        "test": synthetic_encounters(n_test, 3, 200_000),
    }
    splits = {}
    for name, df in frames.items():
        path = out_dir / f"{name}.parquet"
        sha = write_parquet(df, path)
        splits[name] = {
            "file": path.relative_to(root).as_posix(),
            "rows": len(df),
            "patients": int(df["patient_nbr"].nunique()),
            "sha256": sha,
        }
    manifest = {
        "module": "readmission",
        "first_encounter_only": False,
        "group_column": "patient_nbr",
        "features": data_cfg["features"],
        "splits": splits,
    }
    mpath = root / data_cfg["output"]["splits_manifest"]
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    ids = root / data_cfg["data"]["ids_mapping"]
    ids.parent.mkdir(parents=True, exist_ok=True)
    ids.write_text(ids_mapping_text(), encoding="utf-8")
    return root


def small_config(candidates: list[str] | None = None) -> dict[str, Any]:
    """The real pre-registered config with a tiny, fast budget."""
    cfg = copy.deepcopy(load_training_config())
    cfg["search"] = {"n_iter": 1, "n_jobs": 1}
    cfg["cv"]["n_splits"] = 3
    cfg["calibration"]["n_splits"] = 3
    cfg["bootstrap"]["n"] = 30
    cfg["models"]["random_forest"]["params"]["n_estimators"] = 30
    for name in ("lightgbm", "xgboost", "catboost"):
        cfg["models"][name]["params"]["n_estimators"] = 60
    if candidates is not None:
        cfg["candidates"] = candidates
    return cfg


@pytest.fixture(scope="session")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_project(tmp_path_factory.mktemp("module_c_project"))


@pytest.fixture(scope="session")
def trained(project: Path) -> tuple[Path, dict[str, Any], Any]:
    from modules.hospital_outcome.training.train import train_all

    cfg = small_config()
    return project, cfg, train_all(cfg, project)


@pytest.fixture(scope="session")
def models_dir(trained: tuple[Path, dict[str, Any], Any]) -> Path:
    root, cfg, _ = trained
    return root / cfg["output"]["models_dir"]
