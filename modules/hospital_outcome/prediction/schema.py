"""Module C input schema: one hospital encounter at discharge, friendly names -> model columns.

Ranges are plausibility limits for data entry (``time_in_hospital`` 1-14 days as in the source
data; counts >= 0). Admission type, discharge disposition and admission source accept either the
UCI IDS_mapping ID (e.g. ``1``) or its description (e.g. ``"Emergency"``); those and
``payer_code`` / ``medical_specialty`` are checked against the categories stored in the model
metadata by the predictor. Diagnoses: see ``diagnosis.py`` (ICD-9, ICD-10 or group).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from modules.hospital_outcome.training.features import AGE_BANDS, age_band_to_ordinal

Gender = Literal["Female", "Male"]
Race = Literal["Caucasian", "AfricanAmerican", "Hispanic", "Asian", "Other"]
GluSerum = Literal["None", "Norm", ">200", ">300"]
A1C = Literal["None", "Norm", ">7", ">8"]
MedStatus = Literal["No", "Steady", "Up", "Down"]
DiagGroup = Literal[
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


def _f(
    unit: str, col: str | None, ge: float | None = None, le: float | None = None, **kw: Any
) -> Any:
    extra: dict[str, Any] = {"unit": unit, "column": col}
    return Field(default=None, ge=ge, le=le, json_schema_extra=extra, **kw)


class ModuleCInput(BaseModel):
    """One encounter. ``FIELD_MAP`` gives the model column of each direct field."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_id: str | None = Field(default=None, max_length=100, description="Your identifier")

    # Demographics
    age_band: str | None = _f("band", "age_ordinal", description=f"one of {AGE_BANDS}")
    age_years: float | None = _f(
        "years", "age_ordinal", 0, 120, description="Alternative to age_band"
    )
    gender: Gender | None = _f("category", "gender")
    race: Race | None = _f("category", "race")

    # Encounter
    admission_type: int | str | None = _f("ID or description", "admission_type")
    discharge_disposition: int | str | None = _f("ID or description", "discharge_disposition")
    admission_source: int | str | None = _f("ID or description", "admission_source")
    time_in_hospital: int | None = _f("days", "time_in_hospital", 1, 14)
    num_lab_procedures: int | None = _f("count", "num_lab_procedures", 0, 300)
    num_procedures: int | None = _f("count", "num_procedures", 0, 50)
    num_medications: int | None = _f("count", "num_medications", 0, 300)
    number_outpatient: int | None = _f("visits, past year", "number_outpatient", 0, 200)
    number_emergency: int | None = _f("visits, past year", "number_emergency", 0, 200)
    number_inpatient: int | None = _f("admissions, past year", "number_inpatient", 0, 100)
    number_diagnoses: int | None = _f("count", "number_diagnoses", 1, 50)
    payer_code: str | None = _f("category", "payer_code", max_length=50)
    medical_specialty: str | None = _f("category", "medical_specialty", max_length=100)

    # Diagnoses: one of ICD-9 code, ICD-10 code or group per slot
    diag_1: str | None = _f("ICD-9 code", None, max_length=10, description="Primary diagnosis")
    diag_1_icd10: str | None = _f("ICD-10 code", None, max_length=10)
    diag_1_group: DiagGroup | None = _f("group", "diag_1_group")
    diag_2: str | None = _f("ICD-9 code", None, max_length=10, description="Secondary diagnosis")
    diag_2_icd10: str | None = _f("ICD-10 code", None, max_length=10)
    diag_2_group: DiagGroup | None = _f("group", "diag_2_group")
    diag_3: str | None = _f("ICD-9 code", None, max_length=10, description="Additional diagnosis")
    diag_3_icd10: str | None = _f("ICD-10 code", None, max_length=10)
    diag_3_group: DiagGroup | None = _f("group", "diag_3_group")

    # Laboratory ("None" = test not done, as in the source data)
    max_glu_serum: GluSerum | None = _f("category", "max_glu_serum")
    A1Cresult: A1C | None = _f("category", "A1Cresult")

    # Diabetes medication during the encounter
    insulin: MedStatus | None = _f("category", "insulin")
    metformin: MedStatus | None = _f("category", "metformin")
    n_meds_used: int | None = _f("count of 23 diabetes drugs", "n_meds_used", 0, 23)
    n_meds_changed: int | None = _f("count", "n_meds_changed", 0, 23)
    n_meds_up: int | None = _f("count", "n_meds_up", 0, 23)
    n_meds_down: int | None = _f("count", "n_meds_down", 0, 23)
    medication_changed: bool | None = _f("yes/no", "change", description="Any diabetes med change")
    on_diabetes_medication: bool | None = _f("yes/no", "diabetesMed")

    @model_validator(mode="after")
    def _consistent(self) -> ModuleCInput:
        if self.age_band is not None:
            age_band_to_ordinal(self.age_band)  # raises ValueError for an unknown band
        for k in (1, 2, 3):
            given = [
                f
                for f in (f"diag_{k}", f"diag_{k}_icd10", f"diag_{k}_group")
                if getattr(self, f) is not None
            ]
            if len(given) > 1:
                raise ValueError(f"give only one of {given} for diagnosis {k}")
        up, down, changed = self.n_meds_up, self.n_meds_down, self.n_meds_changed
        if None not in (up, down, changed) and up + down != changed:  # type: ignore[operator]
            raise ValueError("n_meds_up + n_meds_down must equal n_meds_changed")
        if None not in (changed, self.n_meds_used) and changed > self.n_meds_used:  # type: ignore[operator]
            raise ValueError("n_meds_changed cannot exceed n_meds_used")
        return self

    def age_ordinal(self) -> int | None:
        if self.age_band is not None:
            return age_band_to_ordinal(self.age_band)
        if self.age_years is not None:
            return min(int(self.age_years) // 10, 9)
        return None


# Friendly field -> model column for fields copied as they are.
FIELD_MAP: dict[str, str] = {
    "gender": "gender",
    "race": "race",
    "time_in_hospital": "time_in_hospital",
    "num_lab_procedures": "num_lab_procedures",
    "num_procedures": "num_procedures",
    "num_medications": "num_medications",
    "number_outpatient": "number_outpatient",
    "number_emergency": "number_emergency",
    "number_inpatient": "number_inpatient",
    "number_diagnoses": "number_diagnoses",
    "max_glu_serum": "max_glu_serum",
    "A1Cresult": "A1Cresult",
    "insulin": "insulin",
    "metformin": "metformin",
    "n_meds_used": "n_meds_used",
    "n_meds_changed": "n_meds_changed",
    "n_meds_up": "n_meds_up",
    "n_meds_down": "n_meds_down",
}
ID_FIELDS = ["admission_type", "discharge_disposition", "admission_source"]
FREE_CATEGORY_FIELDS = ["payer_code", "medical_specialty"]

# Missing any of these -> insufficient_data (age = age_band or age_years; diag_1 = any form).
CORE_FIELDS = [
    "age",
    "admission_type",
    "discharge_disposition",
    "time_in_hospital",
    "number_inpatient",
    "num_medications",
    "diag_1",
]


def core_present(rec: ModuleCInput, field: str) -> bool:
    if field == "age":
        return rec.age_band is not None or rec.age_years is not None
    if field == "diag_1":
        return any(getattr(rec, f) is not None for f in ("diag_1", "diag_1_icd10", "diag_1_group"))
    return getattr(rec, field) is not None


__all__ = [
    "CORE_FIELDS",
    "FIELD_MAP",
    "FREE_CATEGORY_FIELDS",
    "ID_FIELDS",
    "ModuleCInput",
    "core_present",
]
