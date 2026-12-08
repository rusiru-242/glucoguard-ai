"""FastAPI dependencies: settings, model registry and the optional API key."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from backend.app.auth import JWTError, verify_access_token
from backend.app.config import Settings
from backend.app.errors import APIError
from backend.app.services.registry import ModelRegistry

api_key_header = APIKeyHeader(
    name="X-API-Key", auto_error=False, description="Required if API_KEY is set"
)
bearer_auth = HTTPBearer(auto_error=False, description="Bearer JWT from POST /api/v1/auth/login")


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


def require_jwt(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_auth)] = None,
) -> None:
    """Validate Bearer JWT when ``AUTH_REQUIRED=true`` or whenever a Bearer token is supplied."""
    settings: Settings = request.app.state.settings
    if creds is None:
        if settings.auth_required:
            raise APIError(
                401,
                "Unauthorized",
                "A valid Bearer JWT is required.",
                "unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return
    try:
        verify_access_token(creds.credentials, settings.jwt_secret)
    except JWTError as exc:
        raise APIError(
            401,
            "Unauthorized",
            str(exc),
            "invalid-token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[ModelRegistry, Depends(get_registry)]

__all__ = [
    "RegistryDep",
    "SettingsDep",
    "get_registry",
    "get_settings",
    "require_api_key",
    "require_jwt",
]
