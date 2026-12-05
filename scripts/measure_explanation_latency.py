"""Phase 08: latency of the predictors with and without explanations.

    python scripts/measure_explanation_latency.py

Per module: ``predict_one`` (1 row) and ``predict_batch`` (1,000 rows) with explanations off
and on (``explain=True`` / ``explain="top3"``). Inputs are one fixed example record per module,
repeated with varied ages / counts (latency does not depend on the clinical content). Model
loading and the one-off explainer build are excluded and reported separately. Writes
reports/xai/latency.json; numbers depend on the machine.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import statistics  # noqa: E402
import time  # noqa: E402
from collections.abc import Callable  # noqa: E402
from functools import partial  # noqa: E402
from typing import Any  # noqa: E402

import pandas as pd  # noqa: E402

from modules.complication_intelligence.prediction.predictor import ModuleBPredictor  # noqa: E402
from modules.early_detection.prediction.predictor import ModuleAPredictor  # noqa: E402
from modules.hospital_outcome.prediction.predictor import ModuleCPredictor  # noqa: E402
from shared.explainability.explainer import DEFAULT_N_JOBS  # noqa: E402
from shared.utilities.config import load_config  # noqa: E402

A_RECORD: dict[str, Any] = {
    "age_years": 52, "sex": "female", "race_ethnicity": "nh_black", "education": "some_college",
    "income_poverty_ratio": 2.1, "bmi": 31.4, "waist_cm": 104, "height_cm": 162,
    "weight_kg": 82.4, "systolic_bp": 134, "diastolic_bp": 82, "told_high_bp": True,
    "on_bp_medication": True, "told_high_cholesterol": False, "total_cholesterol": 205,
    "hdl_cholesterol": 48, "uric_acid": 5.9, "creatinine": 0.82,
    "sedentary_minutes_per_day": 420, "drank_alcohol_past_year": True, "drinks_per_day": 1,
    "smoking_status": "former",
}  # fmt: skip
B_RECORD: dict[str, Any] = {
    "age_years": 62, "diagnosed_diabetes": True, "sex": "female", "race_ethnicity": "nh_asian",
    "income_poverty_ratio": 2.1, "age_at_diagnosis": 50, "taking_insulin": False,
    "taking_diabetes_pills": True, "hba1c": 7.8, "bmi": 31.2, "waist_cm": 104,
    "systolic_bp": 138, "diastolic_bp": 76, "told_high_bp": True, "on_bp_medication": True,
    "total_cholesterol": 182, "hdl_cholesterol": 44, "uric_acid": 5.9, "bun": 18,
    "smoking_status": "former", "history_of_cvd": False,
}  # fmt: skip
C_RECORD: dict[str, Any] = {
    "age_band": "[70-80)", "gender": "Female", "race": "Caucasian", "admission_type": 1,
    "discharge_disposition": 1, "admission_source": 7, "time_in_hospital": 5,
    "num_lab_procedures": 40, "num_procedures": 1, "num_medications": 15,
    "number_outpatient": 0, "number_emergency": 0, "number_inpatient": 2,
    "number_diagnoses": 9, "payer_code": "MC", "medical_specialty": "Cardiology",
    "diag_1": "428", "diag_2": "250.01", "diag_3_group": "respiratory", "max_glu_serum": "None",
    "A1Cresult": ">8", "insulin": "Up", "metformin": "No", "n_meds_used": 2,
    "n_meds_changed": 1, "n_meds_up": 1, "n_meds_down": 0, "medication_changed": True,
    "on_diabetes_medication": True,
}  # fmt: skip
C_AGE_BANDS = [f"[{a}-{a + 10})" for a in range(30, 100, 10)]


def batch(record: dict[str, Any], n: int, vary: Callable[[int], dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame([{**record, "patient_id": f"r{i}", **vary(i)} for i in range(n)])


def timed(fn: Callable[[], Any], repeats: int) -> float:
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    return statistics.median(times)


def main() -> int:
    cfg = load_config("xai.yaml")["latency"]
    n, reps = int(cfg["batch_rows"]), int(cfg["repeats"])
    setups: list[tuple[str, str, Any, dict[str, Any], Callable[[int], dict[str, Any]]]] = [
        ("Module A", "elevated_risk + undiagnosed_diabetes", ModuleAPredictor(root=ROOT),
         A_RECORD, lambda i: {"age_years": 20 + i % 60, "bmi": 20 + (i % 25)}),
        ("Module B", "kidney + cardiovascular + eye + neuropathy", ModuleBPredictor(root=ROOT),
         B_RECORD, lambda i: {"age_years": 50 + i % 30, "hba1c": 6 + (i % 40) / 10}),
        ("Module C", "readmit_30d", ModuleCPredictor(root=ROOT),
         C_RECORD, lambda i: {"age_band": C_AGE_BANDS[i % 7], "number_inpatient": i % 5}),
    ]  # fmt: skip
    rows = []
    for name, models, pred, rec, vary in setups:
        one = {**rec, "patient_id": "r0"}
        t = time.perf_counter()
        pred.predict_one(one, explain=True)  # builds the explainers (background + SHAP setup)
        first = time.perf_counter() - t
        df = batch(rec, n, vary)
        assert set(pred.predict_batch(df).summary["status"]) == {"ok"}
        rows.append(
            {"predictor": name, "model": models, "rows": 1, "first_call_seconds": first,
             "seconds_without": timed(partial(pred.predict_one, one), reps),
             "seconds_with": timed(partial(pred.predict_one, one, explain=True), reps)}
        )  # fmt: skip
        rows.append(
            {"predictor": name, "model": models, "rows": n, "first_call_seconds": None,
             "seconds_without": timed(partial(pred.predict_batch, df), reps),
             "seconds_with": timed(partial(pred.predict_batch, df, explain="top3"), reps)}
        )  # fmt: skip
        print(rows[-2], rows[-1], sep="\n")
    out = {
        "machine": f"{platform.system()} {platform.release()}, {platform.processor()}, "
        f"{os.cpu_count()} logical CPUs, Python {platform.python_version()}",
        "repeats": reps,
        "n_jobs": DEFAULT_N_JOBS,
        "note": "median wall time; model loading and the first explainer build excluded",
        "measurements": rows,
    }
    path = ROOT / "reports" / "xai" / "latency.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
