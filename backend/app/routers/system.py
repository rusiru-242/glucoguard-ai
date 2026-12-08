"""Liveness, readiness and the deployment's batch limits."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter(tags=["system"])


class Health(BaseModel):
    status: str


class Limits(BaseModel):
    runtime_profile: str
    max_upload_mb: float
    max_batch_rows: int
    batch_explain_default: Literal["none", "high_risk", "all"]
    explain_high_risk_max_rows: int | None
    explain_all_c_enabled: bool
    explain_all_max_rows_c: int


class Ready(BaseModel):
    ready: bool
    models: dict[str, str] = {}
    detail: str | None = None


@router.get("/health", summary="Liveness: the process is up", response_model=Health)
def health() -> dict[str, Any]:
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness: every served model is loaded and hash-checked",
    description="With RUNTIME_PROFILE=render-free the research and exploratory Module B models "
    "are checked for their files here and loaded (with their hash checks) on first use.",
    response_model=Ready,
    responses={503: {"model": Ready, "description": "Models are not loaded"}},
)
def ready(request: Request) -> Any:
    reg = getattr(request.app.state, "registry", None)
    if reg is None:
        detail = getattr(request.app.state, "registry_error", None) or "models not loaded"
        return JSONResponse({"ready": False, "models": {}, "detail": detail}, status_code=503)
    return {"ready": True, "models": reg.all_versions(), "detail": None}


@router.get(
    "/limits",
    summary="Batch limits of this deployment (rows, upload size, explanation modes)",
    response_model=Limits,
)
def limits(request: Request) -> dict[str, Any]:
    s = request.app.state.settings
    return {
        "runtime_profile": s.runtime_profile,
        "max_upload_mb": s.max_upload_mb,
        "max_batch_rows": s.max_batch_rows,
        "batch_explain_default": s.batch_explain_default,
        "explain_high_risk_max_rows": s.explain_high_risk_max_rows,
        "explain_all_c_enabled": s.explain_all_c_enabled,
        "explain_all_max_rows_c": s.explain_all_max_rows_c,
    }
