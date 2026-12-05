"""Module A input schema: friendly field names with units and valid ranges -> NHANES columns.

Ranges are plausibility limits for data entry, not reference ranges. Optional fields may be
left out; the model imputes them as it did in training (median + missing indicator).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Sex = Literal["male", "female"]
RaceEthnicity = Literal[
    "mexican_american", "other_hispanic", "nh_white", "nh_black", "nh_asian", "other_multi"
]
Education = Literal["lt_9th_grade", "grade_9_11", "high_school", "some_college", "college_grad"]
Smoking = Literal["never", "former", "current"]


def _f(
    unit: str, nhanes: str | None, ge: float | None = None, le: float | None = None, **kw: Any
) -> Any:
    extra: dict[str, Any] = {"unit": unit, "nhanes": nhanes}
    return Field(default=None, ge=ge, le=le, json_schema_extra=extra, **kw)


class ModuleAInput(BaseModel):
    """One adult. Field names are friendly; ``FIELD_MAP`` gives the NHANES column."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_id: str | None = Field(default=None, max_length=100, description="Your identifier")

    # Eligibility (not model inputs)
    age_years: float | None = _f("years", "RIDAGEYR", 0, 120, description="Age")
    pregnant: bool | None = _f("yes/no", None, description="Currently pregnant")
    diagnosed_diabetes: bool | None = _f(
        "yes/no", None, description="Ever told by a doctor they have diabetes"
    )
    taking_diabetes_medication: bool | None = _f(
        "yes/no", None, description="Taking insulin or diabetes pills"
    )

    # Demographics
    sex: Sex | None = _f("category", "RIAGENDR", description="Sex")
    race_ethnicity: RaceEthnicity | None = _f("category", "RIDRETH3")
    education: Education | None = _f("category", "DMDEDUC2", description="Adults 20+")
    income_poverty_ratio: float | None = _f(
        "ratio", "INDFMPIR", 0, 5, description="Family income / poverty guideline (5 = 5 or more)"
    )

    # Body measures
    bmi: float | None = _f("kg/m2", "BMXBMI", 10, 80, description="Body mass index")
    waist_cm: float | None = _f("cm", "BMXWAIST", 40, 200, description="Waist circumference")
    height_cm: float | None = _f("cm", "BMXHT", 100, 230, description="Standing height")
    weight_kg: float | None = _f("kg", "BMXWT", 20, 300, description="Weight")

    # Blood pressure (mean of readings)
    systolic_bp: float | None = _f("mmHg", "sbp_mean", 60, 260, description="Systolic BP")
    diastolic_bp: float | None = _f("mmHg", "dbp_mean", 30, 150, description="Diastolic BP")
    told_high_bp: bool | None = _f("yes/no", "told_high_bp", description="Ever told high BP")
    on_bp_medication: bool | None = _f(
        "yes/no", "on_bp_meds", description="Currently taking prescribed BP medication"
    )

    # Lipids and chemistry (non-fasting measures only)
    told_high_cholesterol: bool | None = _f("yes/no", "told_high_chol")
    total_cholesterol: float | None = _f("mg/dL", "LBXTC", 50, 700)
    hdl_cholesterol: float | None = _f("mg/dL", "LBDHDD", 5, 250)
    uric_acid: float | None = _f("mg/dL", "LBXSUA", 0.5, 20)
    creatinine: float | None = _f("mg/dL", "LBXSCR", 0.1, 20, description="Serum creatinine")

    # Lifestyle
    sedentary_minutes_per_day: float | None = _f("minutes/day", "PAD680", 0, 1440)
    drank_alcohol_past_year: bool | None = _f("yes/no", "alcohol_past_year")
    drinks_per_day: float | None = _f(
        "drinks/day", "drinks_per_day", 0, 30, description="On drinking days, past 12 months"
    )
    smoking_status: Smoking | None = _f("category", "smoking_status")

    @model_validator(mode="after")
    def _consistent(self) -> ModuleAInput:
        dbp, sbp = self.diastolic_bp, self.systolic_bp
        if dbp is not None and sbp is not None and dbp >= sbp:
            raise ValueError("diastolic_bp must be lower than systolic_bp")
        hdl, tc = self.hdl_cholesterol, self.total_cholesterol
        if hdl is not None and tc is not None and hdl >= tc:
            raise ValueError("hdl_cholesterol must be lower than total_cholesterol")
        if self.drank_alcohol_past_year is False and (self.drinks_per_day or 0) > 0:
            raise ValueError("drinks_per_day > 0 but drank_alcohol_past_year is false")
        return self


# Friendly field -> NHANES / harmonised column (model inputs only).
FIELD_MAP: dict[str, str] = {
    "age_years": "RIDAGEYR",
    "sex": "RIAGENDR",
    "race_ethnicity": "RIDRETH3",
    "education": "DMDEDUC2",
    "income_poverty_ratio": "INDFMPIR",
    "bmi": "BMXBMI",
    "waist_cm": "BMXWAIST",
    "height_cm": "BMXHT",
    "weight_kg": "BMXWT",
    "systolic_bp": "sbp_mean",
    "diastolic_bp": "dbp_mean",
    "told_high_bp": "told_high_bp",
    "on_bp_medication": "on_bp_meds",
    "told_high_cholesterol": "told_high_chol",
    "total_cholesterol": "LBXTC",
    "hdl_cholesterol": "LBDHDD",
    "uric_acid": "LBXSUA",
    "creatinine": "LBXSCR",
    "sedentary_minutes_per_day": "PAD680",
    "drank_alcohol_past_year": "alcohol_past_year",
    "drinks_per_day": "drinks_per_day",
    "smoking_status": "smoking_status",
}


def missing_core_mask(df: Any) -> Any:
    """Rows (NHANES column names) the predictor would return as ``insufficient_data``.

    Core fields: age, sex, BMI (or height + weight) or waist, systolic BP. Mirrors
    ``predictor.eligibility`` for tables such as the validation split.
    """
    bmi_ok = df["BMXBMI"].notna() | (df["BMXHT"].notna() & df["BMXWT"].notna())
    ok = (
        df["RIDAGEYR"].notna()
        & df["RIAGENDR"].notna()
        & (bmi_ok | df["BMXWAIST"].notna())
        & df["sbp_mean"].notna()
    )
    return ~ok


ELIGIBILITY_FIELDS = ["age_years", "pregnant", "diagnosed_diabetes", "taking_diabetes_medication"]

__all__ = ["ELIGIBILITY_FIELDS", "FIELD_MAP", "ModuleAInput", "missing_core_mask"]
