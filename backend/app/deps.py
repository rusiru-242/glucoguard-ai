"""FastAPI dependencies: settings, model registry and the optional API key."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from backend.app.config import Settings
from backend.app.errors import APIError
from backend.app.services.registry import ModelRegistry

api_key_header = APIKeyHeader(
    name="X-API-Key", auto_error=False, description="Required if API_KEY is set"
)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_registry(request: Request) -> ModelRegistry:
    reg: ModelRegistry | None = getattr(request.app.state, "registry", None)
    if reg is None:
        raise APIError(
            503, "Models not loaded", "The models are not loaded; see GET /ready.", "not-ready"
        )
    return reg


def require_api_key(
    request: Request, key: Annotated[str | None, Depends(api_key_header)] = None
) -> None:
    """If ``API_KEY`` is set, the ``X-API-Key`` header must match it (constant-time compare)."""
    expected = request.app.state.settings.api_key
    if not expected:
        return
    if key is None or not hmac.compare_digest(key.encode(), expected.encode()):
        raise APIError(
            401,
            "Unauthorized",
            "A valid X-API-Key header is required.",
            "unauthorized",
            headers={"WWW-Authenticate": "ApiKey"},
        )


SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[ModelRegistry, Depends(get_registry)]

__all__ = ["RegistryDep", "SettingsDep", "get_registry", "get_settings", "require_api_key"]
