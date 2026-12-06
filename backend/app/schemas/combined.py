"""Combined (A + B + C) request: one patient in sections.

Section fields are the predictors' own input fields, with the same names and types; ranges and
consistency rules are checked per module, so a value one module rejects makes only that module
``invalid``. ``hospital_encounter`` takes the Module C encounter fields; its age, gender and
race default to the patient's demographics (see ``backend/app/services/combined.py``).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, create_model

from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.schema import ModuleCInput

SECTIONS: dict[str, list[str]] = {
    "demographics": [
        "age_years",
        "sex",
        "race_ethnicity",
        "education",
        "income_poverty_ratio",
        "pregnant",
    ],
    "measurements": ["bmi", "waist_cm", "height_cm", "weight_kg", "systolic_bp", "diastolic_bp"],
    "labs": ["hba1c", "total_cholesterol", "hdl_cholesterol", "uric_acid", "creatinine", "bun"],
    "diabetes": [
        "diagnosed_diabetes",
        "age_at_diagnosis",
        "diabetes_duration_years",
        "taking_insulin",
        "taking_diabetes_pills",
        "taking_diabetes_medication",
    ],
    "history": [
        "told_high_bp",
        "on_bp_medication",
        "told_high_cholesterol",
        "history_of_cvd",
        "smoking_status",
        "drank_alcohol_past_year",
        "drinks_per_day",
        "sedentary_minutes_per_day",
    ],
}
SECTION_DOCS = {
    "demographics": "Age, sex, race/ethnicity, education, income, pregnancy",
    "measurements": "Body measures and mean blood pressure",
    "labs": "Laboratory values (non-fasting)",
    "diabetes": "Diagnosis status, history and treatment; decides routing to Module A or B",
    "history": "Blood pressure / cholesterol history, CVD history and lifestyle",
    "hospital_encounter": "Module C encounter at discharge; if present, Module C runs",
}
ENCOUNTER_FIELDS = [f for f in ModuleCInput.model_fields if f != "patient_id"]


def _source(name: str) -> Any:
    for model in (ModuleAInput, ModuleBInput):
        if name in model.model_fields:
            return model.model_fields[name]
    raise KeyError(name)


def _section(name: str, key: str, source: Any = None) -> type[BaseModel]:
    fields = SECTIONS[key] if source is None else ENCOUNTER_FIELDS
    defs: dict[str, Any] = {}
    for f in fields:
        info = source.model_fields[f] if source is not None else _source(f)
        extra = info.json_schema_extra if isinstance(info.json_schema_extra, dict) else {}
        defs[f] = (
            info.annotation,
            Field(default=None, description=info.description, json_schema_extra=extra),
        )
    model: type[BaseModel] = create_model(
        name,
        __config__=ConfigDict(extra="forbid", str_strip_whitespace=True),
        __doc__=SECTION_DOCS[key],
        **defs,
    )
    return model


Demographics = _section("Demographics", "demographics")
Measurements = _section("Measurements", "measurements")
Labs = _section("Labs", "labs")
Diabetes = _section("Diabetes", "diabetes")
History = _section("History", "history")
HospitalEncounter = _section("HospitalEncounter", "hospital_encounter", ModuleCInput)


class CombinedInput(BaseModel):
    """One patient. Routing: Module A unless diagnosed with diabetes, Module B if diagnosed,
    Module C if ``hospital_encounter`` is present. Each module reports its own status."""

    model_config = ConfigDict(extra="forbid")

    patient_id: str | None = Field(
        default=None, max_length=100, description="Your pseudonymous identifier (stored)"
    )
    demographics: Demographics = Field(default_factory=Demographics)  # type: ignore[valid-type]
    measurements: Measurements = Field(default_factory=Measurements)  # type: ignore[valid-type]
    labs: Labs = Field(default_factory=Labs)  # type: ignore[valid-type]
    diabetes: Diabetes = Field(default_factory=Diabetes)  # type: ignore[valid-type]
    history: History = Field(default_factory=History)  # type: ignore[valid-type]
    hospital_encounter: HospitalEncounter | None = None  # type: ignore[valid-type]

    def flat(self) -> dict[str, Any]:
        """Patient fields as one flat dict (sections merged; encounter under ``encounter``)."""
        out: dict[str, Any] = {"patient_id": self.patient_id}
        for name in SECTIONS:
            out |= getattr(self, name).model_dump()
        enc = self.hospital_encounter
        out["encounter"] = enc.model_dump() if enc is not None else None
        return out


__all__ = [
    "ENCOUNTER_FIELDS",
    "SECTIONS",
    "CombinedInput",
    "Demographics",
    "Diabetes",
    "History",
    "HospitalEncounter",
    "Labs",
    "Measurements",
]
