"""Combined A + B + C report for one patient."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Query, Request
from pydantic import BaseModel, Field

from backend.app.deps import RegistryDep
from backend.app.routers.predict import ERRORS, Strict
from backend.app.schemas import examples as ex
from backend.app.schemas.combined import CombinedInput
from backend.app.schemas.predictions import (
    ComplicationsResult,
    EarlyDetectionResult,
    InvalidModuleResult,
    ReadmissionResult,
)
from backend.app.services import strict as strict_svc
from backend.app.services.combined import run_combined
from backend.app.services.jsonsafe import PredictionResponse
from backend.app.services.records import record_combined

router = APIRouter(prefix="/predict", tags=["combined"])


class CombinedModules(BaseModel):
    early_detection: EarlyDetectionResult | InvalidModuleResult
    complications: ComplicationsResult | InvalidModuleResult
    readmission: ReadmissionResult | InvalidModuleResult


class CombinedResponse(BaseModel):
    patient_id: str | None
    disclaimer: str
    model_versions: dict[str, str] = Field(description="Every model of every module that ran")
    modules: CombinedModules


def _responses() -> dict[int | str, dict[str, Any]]:
    ok: dict[str, Any] = {"model": CombinedResponse, "description": "Combined report"}
    example = ex.response_example("combined")
    if example is not None:
        ok["content"] = {"application/json": {"example": example}}
    return {200: ok, **ERRORS}


@router.post(
    "/combined",
    summary="Combined report: routes one patient to Modules A, B and C",
    response_model=None,
    responses=_responses(),
)
def combined(
    request: Request,
    reg: RegistryDep,
    patient: Annotated[
        CombinedInput,
        Body(
            openapi_examples={
                "diagnosed_with_encounter": {
                    "summary": "Diagnosed diabetes + hospital encounter (B and C run)",
                    "value": ex.COMBINED,
                },
                "undiagnosed": {
                    "summary": "No diagnosis, no encounter (A runs)",
                    "value": ex.COMBINED_UNDIAGNOSED,
                },
            }
        ),
    ],
    explain: Annotated[bool, Query(description="Add explanation blocks (default true)")] = True,
    strict: Strict = False,
) -> PredictionResponse:
    """**Routing.** Module A (early detection) applies unless the patient is diagnosed or
    treated for diabetes; Module B (complications) applies to diagnosed patients; Module C
    (readmission) runs only if `hospital_encounter` is given. Every module returns its own
    `status` (`ok`, `not_applicable`, `insufficient_data` or `invalid`); one module's invalid
    input never blocks another. Encounter age, gender and race default to the demographics.

    **strict=true** returns 422 (`required-fields-missing`) when a module that would run lacks
    an input its models use; the default scores with missing values imputed."""
    flat = patient.flat()
    if strict:
        strict_svc.check_combined(reg, patient.model_dump(), flat)
    out = run_combined(reg, flat, explain)
    record_combined(request, out, patient.model_dump())
    return PredictionResponse(out)
