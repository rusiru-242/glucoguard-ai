"""Individual predictions for Modules A, B and C (one person or encounter per request)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Query, Request

from backend.app.deps import RegistryDep
from backend.app.errors import Problem
from backend.app.schemas import examples as ex
from backend.app.schemas.predictions import (
    ComplicationsResponse,
    EarlyDetectionResponse,
    ReadmissionResponse,
)
from backend.app.services import predict as svc
from backend.app.services import strict as strict_svc
from backend.app.services.jsonsafe import PredictionResponse as JSONResponse
from backend.app.services.records import record_individual
from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.schema import ModuleCInput

router = APIRouter(prefix="/predict")
Strict = Annotated[
    bool,
    Query(
        description="Return 422 (`required-fields-missing`, field_errors) when an input that a "
        "model of a module that would run uses is missing (configs/required_fields.yaml). "
        "Default false: missing values are imputed and the estimate is less certain."
    ),
]
Explain = Annotated[
    bool,
    Query(description="Add patient-level explanation blocks to `ok` results (default true)"),
]
ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem, "description": "Missing or wrong X-API-Key (when API_KEY is set)"},
    422: {
        "model": Problem,
        "description": "Input failed validation, or with strict=true a required field of a "
        "module that would run is missing (field_errors lists why)",
    },
    503: {"model": Problem, "description": "Models not loaded"},
}


def _ok(model: type, name: str, description: str) -> dict[int | str, dict[str, Any]]:
    out: dict[str, Any] = {"model": model, "description": description}
    example = ex.response_example(name)
    if example is not None:
        out["content"] = {"application/json": {"example": example}}
    return {200: out, **ERRORS}


@router.post(
    "/early-detection",
    tags=["module A - early detection"],
    summary="Module A: screening estimate for an adult without diagnosed diabetes",
    response_model=None,
    responses=_ok(EarlyDetectionResponse, "early_detection", "Predictor output + model_versions"),
)
def early_detection(
    request: Request,
    reg: RegistryDep,
    record: Annotated[
        ModuleAInput,
        Body(
            openapi_examples={
                "adult": {"summary": "Adult, no diagnosis", "value": ex.EARLY_DETECTION}
            }
        ),
    ],
    explain: Explain = True,
    strict: Strict = False,
) -> JSONResponse:
    """Returns `ok` (estimate, risk category, lab-test prompt), `not_applicable` (under 20,
    pregnant, diagnosed or treated) or `insufficient_data` (core field missing). Not a
    diagnosis."""
    if strict:
        strict_svc.check_early_detection(record)
    out = svc.early_detection(reg, record, explain)
    record_individual(request, "A", out, record.model_dump())
    return JSONResponse(out)


@router.post(
    "/complications",
    tags=["module B - complications"],
    summary="Module B: complication associations for an adult with diagnosed diabetes",
    response_model=None,
    responses=_ok(ComplicationsResponse, "complications", "Predictor output + model_versions"),
)
def complications(
    request: Request,
    reg: RegistryDep,
    record: Annotated[
        ModuleBInput,
        Body(
            openapi_examples={
                "diagnosed": {"summary": "Adult with diagnosed diabetes", "value": ex.COMPLICATIONS}
            }
        ),
    ],
    explain: Explain = True,
    include_exploratory: Annotated[
        bool, Query(description="Add the EXPLORATORY cardiovascular-mortality model")
    ] = False,
    include_research_models: Annotated[
        bool,
        Query(
            description="Add the research full kidney model (`kidney_full`, uses BUN and "
            "uric acid); the default kidney result is the reduced model"
        ),
    ] = False,
    strict: Strict = False,
) -> JSONResponse:
    """Kidney (reduced model), cardiovascular, eye and neuropathy, each with its own status.
    Cross-sectional associations, not forecasts of future complications."""
    if strict:
        strict_svc.check_complications(record, include_research_models, include_exploratory)
    out = svc.complications(reg, record, explain, include_exploratory, include_research_models)
    record_individual(request, "B", out, record.model_dump())
    return JSONResponse(out)


@router.post(
    "/readmission",
    tags=["module C - readmission"],
    summary="Module C: 30-day readmission estimate at discharge",
    response_model=None,
    responses=_ok(ReadmissionResponse, "readmission", "Predictor output + model_versions"),
)
def readmission(
    request: Request,
    reg: RegistryDep,
    record: Annotated[
        ModuleCInput,
        Body(
            openapi_examples={
                "encounter": {"summary": "Encounter at discharge", "value": ex.READMISSION}
            }
        ),
    ],
    explain: Explain = True,
    strict: Strict = False,
) -> JSONResponse:
    """Risk tier (Lower / Average / High), probability and both operating points. Admission
    type, discharge and source accept an IDS_mapping ID or description. Unknown categories
    return 422."""
    if strict:
        strict_svc.check_readmission(reg, record)
    out = svc.readmission(reg, record, explain)
    record_individual(request, "C", out, record.model_dump())
    return JSONResponse(out)
