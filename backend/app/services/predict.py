"""Individual predictions: call a predictor and add ``model_versions``. No model logic here.

The API response for a module is the predictor's output dict, unchanged, plus
``model_versions``; the golden tests check exactly that.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from backend.app.errors import APIError, field_errors
from backend.app.services.registry import ModelRegistry
from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.predictor import InputError
from modules.hospital_outcome.prediction.schema import ModuleCInput

_FIELD_MSG = re.compile(r"^(?P<field>[A-Za-z0-9_]+): (?P<msg>.+)$")


def input_error_fields(errors: list[str]) -> list[dict[str, Any]]:
    """Module C ``InputError`` messages ("payer_code: ...") -> ``[{loc, msg, type}]``."""
    out = []
    for e in errors:
        m = _FIELD_MSG.match(e)
        loc: list[str | int] = [m["field"]] if m else []
        out.append({"loc": loc, "msg": m["msg"] if m else e, "type": "value_error.unknown"})
    return out


def early_detection(reg: ModelRegistry, rec: ModuleAInput, explain: bool) -> dict[str, Any]:
    out = reg.a.predict_one(rec, explain=explain)
    return {**out, "model_versions": reg.versions("A")}


def complications(
    reg: ModelRegistry,
    rec: ModuleBInput,
    explain: bool,
    include_exploratory: bool = False,
    include_research_models: bool = False,
) -> dict[str, Any]:
    reg.ensure_research(include_research_models, include_exploratory)
    out = reg.b.predict_one(
        rec,
        include_exploratory=include_exploratory,
        explain=explain,
        include_research_models=include_research_models,
    )
    versions = reg.versions("B", include_research_models, include_exploratory)
    return {**out, "model_versions": versions}


def readmission(reg: ModelRegistry, rec: ModuleCInput, explain: bool) -> dict[str, Any]:
    try:
        out = reg.c.predict_one(rec, explain=explain)
    except InputError as exc:
        raise APIError(
            422,
            "Invalid input",
            "A value is not known to the readmission model; see field_errors.",
            "validation-error",
            input_error_fields(exc.errors),
        ) from exc
    except ValidationError as exc:  # pragma: no cover - the body is validated before this
        raise APIError(
            422, "Invalid input", None, "validation-error", field_errors(list(exc.errors()))
        ) from exc
    return {**out, "model_versions": reg.versions("C")}


__all__ = ["complications", "early_detection", "input_error_fields", "readmission"]
