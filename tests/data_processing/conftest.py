"""Synthetic, already-harmonised NHANES-like and UCI-like tables (no raw files needed)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from shared.utilities.config import load_config

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CATEGORY_VALUES = ["a", "b", "c"]


def synthetic_nhanes(
    cycles: list[str],
    n: int,
    seed: int,
    extra: list[str] | None = None,
    numeric: list[str] | None = None,
    categorical: list[str] | None = None,
) -> pd.DataFrame:
    """Rows that mostly pass the Module A / B cohorts, with random features and labels."""
    rng = np.random.default_rng(seed)
    parts = []
    for i, cyc in enumerate(cycles):
        m = n
        df = pd.DataFrame(
            {
                "SEQN": np.arange(m, dtype=float) + 100_000 * (i + 1),
                "cycle": cyc,
                "RIDAGEYR": rng.integers(15, 80, m).astype(float),
                "RIDEXPRG": rng.choice([1.0, 2.0, np.nan], m, p=[0.05, 0.25, 0.7]),
                "DIQ010": rng.choice([1.0, 2.0, 3.0, np.nan], m, p=[0.3, 0.6, 0.08, 0.02]),
                "DIQ050": rng.choice([1.0, 2.0], m, p=[0.05, 0.95]),
                "DIQ070": rng.choice([1.0, 2.0, np.nan], m, p=[0.1, 0.4, 0.5]),
                "DIQ080": rng.choice([1.0, 2.0, np.nan], m, p=[0.25, 0.7, 0.05]),
                "LBXGH": np.round(rng.normal(5.7, 0.8, m), 1),
                "LBXGLU": np.where(rng.random(m) < 0.45, np.round(rng.normal(102, 15, m)), np.nan),
                "URDACT": rng.lognormal(2.5, 1.2, m),
                "egfr_ckd_epi_2021": rng.normal(85, 25, m),
                "MCQ160B": rng.choice([1.0, 2.0], m, p=[0.1, 0.9]),
                "MCQ160C": rng.choice([1.0, 2.0], m, p=[0.1, 0.9]),
                "MCQ160D": rng.choice([1.0, 2.0], m, p=[0.05, 0.95]),
                "MCQ160E": rng.choice([1.0, 2.0, np.nan], m, p=[0.1, 0.85, 0.05]),
                "MCQ160F": rng.choice([1.0, 2.0], m, p=[0.08, 0.92]),
                "LEALPN": rng.choice([0.0, 1.0, 2.0, np.nan], m, p=[0.6, 0.2, 0.1, 0.1]),
                "LEARPN": rng.choice([0.0, 1.0, 3.0], m, p=[0.7, 0.2, 0.1]),
                "bp_method": "auscultatory",
                "SDMVPSU": rng.integers(1, 3, m).astype(float),
                "SDMVSTRA": rng.integers(1, 15, m).astype(float),
                "WTINT2YR": rng.uniform(1e3, 5e4, m),
                "WTMEC2YR": rng.uniform(1e3, 5e4, m),
                "WTSAF2YR": rng.uniform(1e3, 5e4, m),
            }
        )
        for col in numeric or []:
            if col not in df:
                vals = rng.normal(50, 10, m)
                vals[rng.random(m) < 0.1] = np.nan
                df[col] = vals
        for col in categorical or []:
            if col not in df:
                df[col] = pd.Series(rng.choice(CATEGORY_VALUES, m)).astype("string")
                df.loc[rng.random(m) < 0.05, col] = pd.NA
        for col in extra or []:
            if col not in df:
                df[col] = rng.normal(0, 1, m)
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


@pytest.fixture
def cfg_a() -> dict[str, Any]:
    return load_config("module_a.yaml")


@pytest.fixture
def cfg_b() -> dict[str, Any]:
    return load_config("module_b.yaml")


@pytest.fixture
def cfg_c() -> dict[str, Any]:
    return load_config("module_c.yaml")


@pytest.fixture
def harm() -> dict[str, Any]:
    return load_config("nhanes_harmonisation.yaml")


@pytest.fixture
def nhanes_a(cfg_a: dict[str, Any]) -> pd.DataFrame:
    f = cfg_a["features"]
    return synthetic_nhanes(
        cfg_a["data"]["cycles"], 300, seed=1, numeric=f["numeric"], categorical=f["categorical"]
    )


def synthetic_encounters(n_patients: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    per = rng.integers(1, 4, n_patients)
    pats = np.repeat(np.arange(1, n_patients + 1) * 7, per)
    n = len(pats)
    meds = load_config("module_c.yaml")["medications"]
    df = pd.DataFrame(
        {
            "encounter_id": rng.permutation(np.arange(n) * 11 + 1000),
            "patient_nbr": pats,
            "race": rng.choice(np.array(["Caucasian", "AfricanAmerican", None], dtype=object), n),
            "gender": rng.choice(["Female", "Male"], n),
            "age": rng.choice(["[40-50)", "[50-60)", "[70-80)", "[90-100)"], n),
            "weight": None,
            "admission_type_id": rng.choice([1, 2, 6], n),
            "discharge_disposition_id": rng.choice(
                [1, 3, 11, 13, 14, 19, 20, 21], n, p=[0.6, 0.2, 0.04, 0.04, 0.04, 0.03, 0.03, 0.02]
            ),
            "admission_source_id": rng.choice([1, 7], n),
            "time_in_hospital": rng.integers(1, 14, n),
            "payer_code": rng.choice(np.array(["MC", None], dtype=object), n),
            "medical_specialty": rng.choice(np.array(["Cardiology", None], dtype=object), n),
            "num_lab_procedures": rng.integers(1, 90, n),
            "num_procedures": rng.integers(0, 6, n),
            "num_medications": rng.integers(1, 40, n),
            "number_outpatient": rng.integers(0, 3, n),
            "number_emergency": rng.integers(0, 2, n),
            "number_inpatient": rng.integers(0, 3, n),
            "diag_1": rng.choice(
                np.array(["250.83", "428", "V57", "786", "996", None], dtype=object), n
            ),
            "diag_2": rng.choice(["250.01", "414", "E888", "530"], n),
            "diag_3": rng.choice(np.array(["401", "599", "715", "174", None], dtype=object), n),
            "number_diagnoses": rng.integers(1, 10, n),
            "max_glu_serum": rng.choice(["None", ">200"], n),
            "A1Cresult": rng.choice(["None", ">7"], n),
            "change": rng.choice(["No", "Ch"], n),
            "diabetesMed": rng.choice(["Yes", "No"], n),
            "readmitted": rng.choice(["<30", ">30", "NO"], n, p=[0.15, 0.35, 0.5]),
        }
    )
    for med in meds:
        df[med] = rng.choice(["No", "Steady", "Up", "Down"], n, p=[0.7, 0.2, 0.05, 0.05])
    return df


@pytest.fixture
def ids_text() -> str:
    return (FIXTURES / "ids_mapping_module_c.csv").read_text(encoding="utf-8")
