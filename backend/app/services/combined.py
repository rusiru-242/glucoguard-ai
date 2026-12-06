"""Combined patient -> Module A / B / C records (field mapping only, no model logic).

Used for the individual combined endpoint and, row by row, for combined batch files.

Mapping rules (documented in documentation/api/combined.md):

- Module A gets its own fields. ``taking_diabetes_medication``, if not given, is derived from
  ``taking_insulin`` / ``taking_diabetes_pills``: true if either is true, false if both are
  false, otherwise left empty.
- Module B gets its own fields.
- Module C gets the ``hospital_encounter`` fields. Age, gender and race default to the
  demographics: ``age_years``; ``sex`` male/female -> Male/Female; ``race_ethnicity`` mapped to
  the UCI race categories (:data:`RACE_TO_UCI`). Values given in the encounter win.
- Routing is done by the predictors' own eligibility rules (A: not diagnosed / not treated;
  B: diagnosed); Module C runs only when an encounter is present.
"""

from __future__ import annotations

from typing import Any

from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.schema import ModuleCInput

A_FIELDS = list(ModuleAInput.model_fields)
B_FIELDS = list(ModuleBInput.model_fields)
C_FIELDS = list(ModuleCInput.model_fields)
SEX_TO_UCI = {"male": "Male", "female": "Female"}
RACE_TO_UCI = {
    "nh_white": "Caucasian",
    "nh_black": "AfricanAmerican",
    "mexican_american": "Hispanic",
    "other_hispanic": "Hispanic",
    "nh_asian": "Asian",
    "other_multi": "Other",
}
NO_ENCOUNTER_REASON = "no hospital_encounter given: Module C (readmission) was not run"
_TRUE = {"true", "yes", "1", "y", "t", "1.0"}
_FALSE = {"false", "no", "0", "n", "f", "0.0"}


def _as_bool(v: Any) -> bool | None | str:
    """Lenient bool for the derivation only; an unreadable value is passed on unchanged."""
    if v is None or isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return str(v)


def _derived_medication(flat: dict[str, Any]) -> Any:
    given = flat.get("taking_diabetes_medication")
    if given is not None:
        return given
    ins, pills = _as_bool(flat.get("taking_insulin")), _as_bool(flat.get("taking_diabetes_pills"))
    for v in (ins, pills):
        if isinstance(v, str):
            return v  # unreadable: Module A reports it as invalid, as Module B does
    if ins is True or pills is True:
        return True
    if ins is False and pills is False:
        return False
    return None


def module_a_record(flat: dict[str, Any]) -> dict[str, Any]:
    rec = {f: flat.get(f) for f in A_FIELDS}
    rec["taking_diabetes_medication"] = _derived_medication(flat)
    return rec


def module_b_record(flat: dict[str, Any]) -> dict[str, Any]:
    return {f: flat.get(f) for f in B_FIELDS}


def module_c_record(flat: dict[str, Any]) -> dict[str, Any] | None:
    enc = flat.get("encounter")
    if enc is None:
        return None
    rec = {f: enc.get(f) for f in C_FIELDS if f != "patient_id"}
    rec["patient_id"] = flat.get("patient_id")
    if rec.get("age_band") is None and rec.get("age_years") is None:
        rec["age_years"] = flat.get("age_years")
    if rec.get("gender") is None and flat.get("sex") is not None:
        sex = flat["sex"]
        rec["gender"] = SEX_TO_UCI.get(str(sex).strip().lower(), sex)
    if rec.get("race") is None and flat.get("race_ethnicity") is not None:
        r = flat["race_ethnicity"]
        rec["race"] = RACE_TO_UCI.get(str(r).strip().lower(), r)
    return rec


__all__ = [
    "A_FIELDS",
    "B_FIELDS",
    "C_FIELDS",
    "NO_ENCOUNTER_REASON",
    "RACE_TO_UCI",
    "SEX_TO_UCI",
    "module_a_record",
    "module_b_record",
    "module_c_record",
]
