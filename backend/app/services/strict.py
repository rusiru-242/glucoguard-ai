"""``strict=true`` on the predict endpoints: 422 when a module that would run lacks a required
input (configs/required_fields.yaml). Without ``strict`` (the default) nothing changes: missing
values are imputed and the estimate is "less certain", as before.

"Would run" uses the predictors' own eligibility rules: Module A unless not applicable (under
20, pregnant, diagnosed or treated), Module B for a diagnosed adult, Module C when an encounter
is given and the discharge is not to death or hospice. Records that fail the schema are left to
the usual validation (a 422 for one module, an ``invalid`` module result in a combined report).
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from backend.app.errors import APIError
from backend.app.services import required_fields as rf
from backend.app.services.combined import module_a_record, module_b_record, module_c_record
from modules.complication_intelligence.prediction.predictor import eligibility as b_eligibility
from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.predictor import eligibility as a_eligibility
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.schema import ModuleCInput
from shared.utilities.paths import get_project_root

TITLE = "Required fields missing"
TYPE = "required-fields-missing"


def _data() -> dict[str, Any]:
    return rf.load(get_project_root())


def _raise(errors: list[dict[str, Any]]) -> None:
    if errors:
        raise APIError(
            422,
            TITLE,
            f"strict=true: {len(errors)} required field(s) missing for the modules that would "
            "run; see field_errors (configs/required_fields.yaml).",
            TYPE,
            errors,
        )


def a_runs(rec: ModuleAInput) -> bool:
    return a_eligibility(rec)[0] != "not_applicable"


def b_runs(rec: ModuleBInput) -> bool:
    return b_eligibility(rec)[0] != "not_applicable"


def c_runs(reg: Any, rec: ModuleCInput) -> bool:
    return not reg.c._excluded_discharge(rec.discharge_disposition)


def check_early_detection(rec: ModuleAInput) -> None:
    if a_runs(rec):
        _raise(rf.missing_api(_data(), "A", rec.model_dump()))


def check_complications(rec: ModuleBInput, research: bool, exploratory: bool) -> None:
    if not b_runs(rec):
        return
    on = {"include_research_models": research, "include_exploratory": exploratory}
    models = {m for m, flag in rf.RESEARCH_FLAG.items() if on[flag]}
    _raise(rf.missing_api(_data(), "B", rec.model_dump(), models))


def check_readmission(reg: Any, rec: ModuleCInput) -> None:
    if c_runs(reg, rec):
        _raise(rf.missing_api(_data(), "C", rec.model_dump()))


def missing_for_combined(reg: Any, patient: dict[str, Any], flat: dict[str, Any]) -> list[Any]:
    """``patient``: the combined request (sections); ``flat``: CombinedInput.flat()."""
    ids: dict[str, Any] = {}
    for section, values in patient.items():
        if isinstance(values, dict):
            ids |= {f"{section}.{k}": v for k, v in values.items()}
    errors: list[dict[str, Any]] = []
    data = _data()
    try:
        if a_runs(ModuleAInput.model_validate(module_a_record(flat))):
            errors += rf.missing_combined(data, "A", ids)
    except ValidationError:
        pass
    try:
        if b_runs(ModuleBInput.model_validate(module_b_record(flat))):
            errors += rf.missing_combined(data, "B", ids)
    except ValidationError:
        pass
    c_raw = module_c_record(flat)
    if c_raw is not None:
        try:
            if c_runs(reg, ModuleCInput.model_validate(c_raw)):
                errors += rf.missing_combined(data, "C", ids)
        except ValidationError:
            pass
    # a field required by several modules is reported once, with each module's message
    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for e in errors:
        key = tuple(e["loc"])
        if key in merged:
            merged[key]["msg"] += "; " + e["msg"]
        else:
            merged[key] = dict(e)
    return list(merged.values())


def check_combined(reg: Any, patient: dict[str, Any], flat: dict[str, Any]) -> None:
    _raise(missing_for_combined(reg, patient, flat))


__all__ = [
    "TITLE",
    "TYPE",
    "check_combined",
    "check_complications",
    "check_early_detection",
    "check_readmission",
    "missing_for_combined",
]
