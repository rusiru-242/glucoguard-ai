"""Fictional example inputs for the OpenAPI docs and the batch templates.

These are made-up input records, not real patients and not results. Response examples are
generated from the real models by scripts/generate_api_examples.py (never written by hand).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EXAMPLES_DIR = Path(__file__).parent / "example_responses"

EARLY_DETECTION: dict[str, Any] = {
    "patient_id": "demo-a-001",
    "age_years": 52,
    "sex": "female",
    "race_ethnicity": "nh_black",
    "education": "some_college",
    "income_poverty_ratio": 2.1,
    "bmi": 31.4,
    "waist_cm": 104,
    "height_cm": 162,
    "weight_kg": 82.4,
    "systolic_bp": 134,
    "diastolic_bp": 82,
    "told_high_bp": True,
    "on_bp_medication": True,
    "told_high_cholesterol": False,
    "total_cholesterol": 205,
    "hdl_cholesterol": 48,
    "uric_acid": 5.9,
    "creatinine": 0.82,
    "sedentary_minutes_per_day": 420,
    "drank_alcohol_past_year": True,
    "drinks_per_day": 1,
    "smoking_status": "former",
}

COMPLICATIONS: dict[str, Any] = {
    "patient_id": "demo-b-001",
    "age_years": 62,
    "diagnosed_diabetes": True,
    "sex": "male",
    "race_ethnicity": "mexican_american",
    "income_poverty_ratio": 1.8,
    "age_at_diagnosis": 50,
    "taking_insulin": False,
    "taking_diabetes_pills": True,
    "hba1c": 7.8,
    "bmi": 31.2,
    "waist_cm": 108,
    "systolic_bp": 138,
    "diastolic_bp": 76,
    "told_high_bp": True,
    "on_bp_medication": True,
    "total_cholesterol": 182,
    "hdl_cholesterol": 41,
    "smoking_status": "former",
}

READMISSION: dict[str, Any] = {
    "patient_id": "demo-c-001",
    "age_band": "[70-80)",
    "gender": "Female",
    "race": "Caucasian",
    "admission_type": 1,
    "discharge_disposition": 1,
    "admission_source": 7,
    "time_in_hospital": 5,
    "num_lab_procedures": 40,
    "num_procedures": 1,
    "num_medications": 15,
    "number_outpatient": 0,
    "number_emergency": 0,
    "number_inpatient": 2,
    "number_diagnoses": 9,
    "payer_code": "MC",
    "medical_specialty": "Cardiology",
    "diag_1": "428",
    "diag_2": "250.01",
    "diag_3_group": "respiratory",
    "max_glu_serum": "None",
    "A1Cresult": ">8",
    "insulin": "Up",
    "metformin": "No",
    "n_meds_used": 2,
    "n_meds_changed": 1,
    "n_meds_up": 1,
    "n_meds_down": 0,
    "medication_changed": True,
    "on_diabetes_medication": True,
}

COMBINED: dict[str, Any] = {
    "patient_id": "demo-combined-001",
    "demographics": {
        "age_years": 67,
        "sex": "female",
        "race_ethnicity": "nh_white",
        "income_poverty_ratio": 3.2,
    },
    "measurements": {
        "bmi": 33.0,
        "height_cm": 170,
        "weight_kg": 95.4,
        "waist_cm": 110,
        "systolic_bp": 146,
        "diastolic_bp": 72,
    },
    "labs": {"hba1c": 8.1, "total_cholesterol": 176, "hdl_cholesterol": 45},
    "diabetes": {
        "diagnosed_diabetes": True,
        "age_at_diagnosis": 55,
        "taking_insulin": True,
        "taking_diabetes_pills": True,
    },
    "history": {"told_high_bp": True, "on_bp_medication": True, "smoking_status": "never"},
    "hospital_encounter": {
        "admission_type": "Emergency",
        "discharge_disposition": "Discharged to home",
        "admission_source": "Emergency Room",
        "time_in_hospital": 4,
        "num_lab_procedures": 45,
        "num_procedures": 0,
        "num_medications": 18,
        "number_outpatient": 1,
        "number_emergency": 0,
        "number_inpatient": 1,
        "number_diagnoses": 9,
        "payer_code": "MC",
        "medical_specialty": "InternalMedicine",
        "diag_1": "428",
        "diag_2": "250.02",
        "diag_3": "401",
        "max_glu_serum": "None",
        "A1Cresult": ">8",
        "insulin": "Steady",
        "metformin": "Steady",
        "n_meds_used": 2,
        "n_meds_changed": 0,
        "n_meds_up": 0,
        "n_meds_down": 0,
        "medication_changed": False,
        "on_diabetes_medication": True,
    },
}

COMBINED_UNDIAGNOSED: dict[str, Any] = {
    "patient_id": "demo-combined-002",
    "demographics": {"age_years": 45, "sex": "male", "race_ethnicity": "other_hispanic"},
    "measurements": {
        "bmi": 29.5,
        "height_cm": 178,
        "weight_kg": 93.5,
        "waist_cm": 101,
        "systolic_bp": 128,
        "diastolic_bp": 80,
    },
    "labs": {"total_cholesterol": 210, "hdl_cholesterol": 39},
    "diabetes": {"diagnosed_diabetes": False},
    "history": {"smoking_status": "current", "drank_alcohol_past_year": True, "drinks_per_day": 2},
}


def response_example(name: str) -> dict[str, Any] | None:
    """Generated response example (scripts/generate_api_examples.py), if present."""
    path = EXAMPLES_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


__all__ = [
    "COMBINED",
    "COMBINED_UNDIAGNOSED",
    "COMPLICATIONS",
    "EARLY_DETECTION",
    "READMISSION",
    "response_example",
]
