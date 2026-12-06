"""Liveness and readiness."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter(tags=["system"])


class Health(BaseModel):
    status: str


class Ready(BaseModel):
    ready: bool
    models: dict[str, str] = {}
    detail: str | None = None


@router.get("/health", summary="Liveness: the process is up", response_model=Health)
def health() -> dict[str, Any]:
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness: every model is loaded and hash-checked",
    response_model=Ready,
    responses={503: {"model": Ready, "description": "Models are not loaded"}},
)
def ready(request: Request) -> Any:
    reg = getattr(request.app.state, "registry", None)
    if reg is None:
        detail = getattr(request.app.state, "registry_error", None) or "models not loaded"
        return JSONResponse({"ready": False, "models": {}, "detail": detail}, status_code=503)
    return {"ready": True, "models": reg.all_versions(), "detail": None}
