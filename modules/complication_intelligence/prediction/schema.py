"""Module B input schema: friendly field names with units and valid ranges -> NHANES columns.

For adults with diagnosed diabetes. Ranges are plausibility limits for data entry, not reference
ranges. Optional fields may be left out; each model imputes them as it did in training. A field
missing from a complication's ``core_fields`` (model metadata) makes only that complication
``insufficient_data``.

Neuropathy section: the neuropathy model was trained on NHANES 1999-2004, which had no lipids,
smoking or blood-pressure questionnaire; it uses only age, sex, race/ethnicity (5 groups:
``nh_asian`` is folded into ``other_multi``), income, BMI, waist, blood pressure, HbA1c,
diabetes duration and treatment. See ``NEUROPATHY_FIELDS``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Sex = Literal["male", "female"]
RaceEthnicity = Literal[
    "mexican_american", "other_hispanic", "nh_white", "nh_black", "nh_asian", "other_multi"
]
Smoking = Literal["never", "former", "current"]


def _f(
    unit: str, nhanes: str | None, ge: float | None = None, le: float | None = None, **kw: Any
) -> Any:
    extra: dict[str, Any] = {"unit": unit, "nhanes": nhanes}
    return Field(default=None, ge=ge, le=le, json_schema_extra=extra, **kw)


class ModuleBInput(BaseModel):
    """One adult with diagnosed diabetes. ``FIELD_MAP`` gives the NHANES column of each field."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_id: str | None = Field(default=None, max_length=100, description="Your identifier")

    # Eligibility
    age_years: float | None = _f("years", "RIDAGEYR", 0, 120, description="Age")
    diagnosed_diabetes: bool | None = _f(
        "yes/no", "DIQ010", description="Ever told by a doctor they have diabetes"
    )

    # Demographics
    sex: Sex | None = _f("category", "RIAGENDR")
    race_ethnicity: RaceEthnicity | None = _f("category", "RIDRETH3")
    income_poverty_ratio: float | None = _f(
        "ratio", "INDFMPIR", 0, 5, description="Family income / poverty guideline (5 = 5 or more)"
    )

    # Diabetes history
    age_at_diagnosis: float | None = _f(
        "years", "DID040", 0, 120, description="Age when first told they had diabetes"
    )
    diabetes_duration_years: float | None = _f(
        "years", "diabetes_duration", 0, 100, description="Alternative to age_at_diagnosis"
    )
    taking_insulin: bool | None = _f("yes/no", "DIQ050")
    taking_diabetes_pills: bool | None = _f("yes/no", "DIQ070")
    hba1c: float | None = _f("%", "LBXGH", 3, 20, description="Glycated haemoglobin (HbA1c)")

    # Body measures
    bmi: float | None = _f("kg/m2", "BMXBMI", 10, 80)
    waist_cm: float | None = _f("cm", "BMXWAIST", 40, 200)
    height_cm: float | None = _f("cm", "BMXHT", 100, 230)
    weight_kg: float | None = _f("kg", "BMXWT", 20, 300)

    # Blood pressure (mean of readings)
    systolic_bp: float | None = _f("mmHg", "sbp_mean", 60, 260)
    diastolic_bp: float | None = _f("mmHg", "dbp_mean", 30, 150)
    told_high_bp: bool | None = _f("yes/no", "told_high_bp", description="Ever told high BP")
    on_bp_medication: bool | None = _f("yes/no", "on_bp_meds")

    # Laboratory
    total_cholesterol: float | None = _f("mg/dL", "LBXTC", 50, 700)
    hdl_cholesterol: float | None = _f("mg/dL", "LBDHDD", 5, 250)
    # Used only by the research full kidney model (include_research_models=True); the default
    # (reduced) kidney model and the other complications do not need them.
    uric_acid: float | None = _f(
        "mg/dL", "LBXSUA", 0.5, 20, description="Uric acid (research full kidney model only)"
    )
    bun: float | None = _f(
        "mg/dL",
        "LBXSBU",
        1,
        150,
        description="Blood urea nitrogen (research full kidney model only)",
    )

    # Lifestyle and history
    smoking_status: Smoking | None = _f("category", "smoking_status")
    history_of_cvd: bool | None = _f(
        "yes/no",
        "cvd_history",
        description="Ever told CHF, CHD, angina, heart attack or stroke (exploratory model only)",
    )

    @model_validator(mode="after")
    def _consistent(self) -> ModuleBInput:
        dbp, sbp = self.diastolic_bp, self.systolic_bp
        if dbp is not None and sbp is not None and dbp >= sbp:
            raise ValueError("diastolic_bp must be lower than systolic_bp")
        hdl, tc = self.hdl_cholesterol, self.total_cholesterol
        if hdl is not None and tc is not None and hdl >= tc:
            raise ValueError("hdl_cholesterol must be lower than total_cholesterol")
        age, dx = self.age_years, self.age_at_diagnosis
        if age is not None and dx is not None and dx > age:
            raise ValueError("age_at_diagnosis cannot be greater than age_years")
        dur = self.diabetes_duration_years
        if age is not None and dur is not None and dur > age:
            raise ValueError("diabetes_duration_years cannot be greater than age_years")
        if age is not None and dx is not None and dur is not None and abs(age - dx - dur) > 1:
            raise ValueError(
                "age_at_diagnosis and diabetes_duration_years disagree by more than 1 year"
            )
        return self


# Friendly field -> NHANES / harmonised column (model inputs and derivation sources).
FIELD_MAP: dict[str, str] = {
    "age_years": "RIDAGEYR",
    "sex": "RIAGENDR",
    "race_ethnicity": "RIDRETH3",
    "income_poverty_ratio": "INDFMPIR",
    "age_at_diagnosis": "DID040",
    "hba1c": "LBXGH",
    "bmi": "BMXBMI",
    "waist_cm": "BMXWAIST",
    "height_cm": "BMXHT",
    "weight_kg": "BMXWT",
    "systolic_bp": "sbp_mean",
    "diastolic_bp": "dbp_mean",
    "told_high_bp": "told_high_bp",
    "on_bp_medication": "on_bp_meds",
    "total_cholesterol": "LBXTC",
    "hdl_cholesterol": "LBDHDD",
    "uric_acid": "LBXSUA",
    "bun": "LBXSBU",
    "smoking_status": "smoking_status",
    "history_of_cvd": "cvd_history",
}

# Fields used by the neuropathy model (1999-2004 training data).
NEUROPATHY_FIELDS = [
    "age_years",
    "sex",
    "race_ethnicity",
    "income_poverty_ratio",
    "bmi",
    "waist_cm",
    "systolic_bp",
    "diastolic_bp",
    "hba1c",
    "age_at_diagnosis",
    "diabetes_duration_years",
    "taking_insulin",
    "taking_diabetes_pills",
]

# RIDRETH3 (2011+) -> RIDRETH1 (1999-2004): non-Hispanic Asian was not a separate group.
RIDRETH3_TO_RIDRETH1 = {
    "mexican_american": "mexican_american",
    "other_hispanic": "other_hispanic",
    "nh_white": "nh_white",
    "nh_black": "nh_black",
    "nh_asian": "other_multi",
    "other_multi": "other_multi",
}


def core_field_present(rec: ModuleBInput, field: str) -> bool:
    """Whether a metadata ``core_fields`` entry is supplied (duration has two sources)."""
    if field == "diabetes_duration":
        return rec.diabetes_duration_years is not None or rec.age_at_diagnosis is not None
    if field == "bmi":
        return rec.bmi is not None or (rec.height_cm is not None and rec.weight_kg is not None)
    return getattr(rec, field) is not None


__all__ = [
    "FIELD_MAP",
    "NEUROPATHY_FIELDS",
    "RIDRETH3_TO_RIDRETH1",
    "ModuleBInput",
    "core_field_present",
]
