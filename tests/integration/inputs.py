"""Turn processed VALIDATION rows into API inputs, and API responses into golden projections.

The golden files (tests/integration/golden/) hold only row positions and model outputs, never
patient inputs: inputs are rebuilt here from the git-ignored validation splits, whose SHA-256 is
recorded in the golden file and checked first.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modules.complication_intelligence.prediction.schema import FIELD_MAP as B_FIELDS
from modules.early_detection.prediction.schema import FIELD_MAP as A_FIELDS
from modules.hospital_outcome.training.benchmark import friendly_records as c_friendly
from shared.utilities.paths import get_project_root

ROOT = get_project_root()
GOLDEN_DIR = Path(__file__).parent / "golden"
GOLDEN_ROWS = 50
GOLDEN_SEED = 42
# the split each module's golden rows come from (B: the kidney table covers kidney, CVD and eye
# inputs; neuropathy is scored from the same rows, as the API would for such a patient)
SPLITS = {
    "A": "models/module_a/elevated_risk/metadata.json",
    "B": "models/module_b/kidney_reduced/metadata.json",
    "C": "models/module_c/readmit_30d/metadata.json",
}
ENDPOINTS = {"A": "early-detection", "B": "complications", "C": "readmission"}
BOOL_COLS = {"told_high_bp", "on_bp_meds", "told_high_chol", "alcohol_past_year", "cvd_history"}
TREATMENT = {  # diabetes_treatment -> (taking_insulin, taking_diabetes_pills)
    "none": (False, False),
    "pills_only": (False, True),
    "insulin_only": (True, False),
    "insulin_and_pills": (True, True),
}


def split_path(code: str) -> Path:
    meta = json.loads((ROOT / SPLITS[code]).read_text(encoding="utf-8"))
    return ROOT / meta["training_data"]["val"]["file"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def positions(n_rows: int) -> list[int]:
    rng = np.random.default_rng(GOLDEN_SEED)
    return sorted(int(i) for i in rng.choice(n_rows, size=GOLDEN_ROWS, replace=False))


def _py(v: Any) -> Any:
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA:
        return None
    if isinstance(v, np.generic):
        v = v.item()
    return v


def _mapped(row: pd.Series, fields: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for friendly, col in fields.items():
        if col not in row.index:
            continue
        v = _py(row[col])
        if v is not None and col in BOOL_COLS:
            v = bool(v)
        out[friendly] = v
    return out


def friendly_a(row: pd.Series, pos: int) -> dict[str, Any]:
    return {"patient_id": f"val-a-{pos}", **_mapped(row, A_FIELDS)}


def friendly_b(row: pd.Series, pos: int) -> dict[str, Any]:
    rec = {"patient_id": f"val-b-{pos}", "diagnosed_diabetes": True, **_mapped(row, B_FIELDS)}
    rec["diabetes_duration_years"] = _py(row["diabetes_duration"])
    treatment = _py(row["diabetes_treatment"])
    if treatment is not None:
        rec["taking_insulin"], rec["taking_diabetes_pills"] = TREATMENT[treatment]
    return rec


def inputs(code: str) -> tuple[list[int], list[dict[str, Any]], Path]:
    path = split_path(code)
    df = pd.read_parquet(path)
    pos = positions(len(df))
    rows = df.iloc[pos]
    if code == "A":
        recs = [friendly_a(r, p) for p, (_, r) in zip(pos, rows.iterrows(), strict=True)]
    elif code == "B":
        recs = [friendly_b(r, p) for p, (_, r) in zip(pos, rows.iterrows(), strict=True)]
    else:
        frame = c_friendly(rows.reset_index(drop=True))
        recs = []
        for p, (_, r) in zip(pos, frame.iterrows(), strict=True):
            rec = {k: _py(v) for k, v in r.to_dict().items()}
            rec["patient_id"] = f"val-c-{p}"
            recs.append(rec)
    return pos, [{k: v for k, v in r.items() if v is not None} for r in recs], path


PROJECTED = (
    "status",
    "probability",
    "risk_category",
    "recommend_lab_test",
    "undiagnosed_diabetes_probability",
    "in_top_20_percent",
)


def _factors(items: list[dict[str, Any]]) -> list[list[Any]]:
    return [[i.get("feature") or i.get("name"), i["direction"], i["share"]] for i in items]


def project(res: dict[str, Any]) -> dict[str, Any]:
    """The parts of a module result the golden test pins: outputs and the top factors."""
    out: dict[str, Any] = {k: res[k] for k in PROJECTED if k in res}
    for key in ("explanation", "lab_test_explanation"):
        e = res.get(key)
        if e:
            out[key] = {s: _factors(e[s]) for s in ("top_increasing", "top_decreasing")}
    if isinstance(res.get("complications"), dict):
        out["complications"] = {k: project(v) for k, v in sorted(res["complications"].items())}
    return out


__all__ = [
    "ENDPOINTS",
    "GOLDEN_DIR",
    "inputs",
    "positions",
    "project",
    "sha256",
    "split_path",
]
