"""JWT authentication endpoints (username + password login and current-user check)."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from backend.app.auth import JWTError, create_access_token, verify_access_token
from backend.app.deps import SettingsDep
from backend.app.errors import APIError, Problem

router = APIRouter(prefix="/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str


class MeResponse(BaseModel):
    username: str
    exp: int


@router.post(
    "/login",
    summary="Exchange username and password for a signed HS256 JWT access token",
    response_model=TokenResponse,
    responses={401: {"model": Problem, "description": "Invalid username or password"}},
)
def login(body: LoginRequest, settings: SettingsDep) -> TokenResponse:
    user_ok = hmac.compare_digest(body.username.strip().encode(), settings.auth_username.encode())
    pass_ok = hmac.compare_digest(body.password.encode(), settings.auth_password.encode())
    if not (user_ok and pass_ok):
        raise APIError(
            401,
            "Unauthorized",
            "Invalid username or password.",
            "invalid-credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, expires_in = create_access_token(
        subject=settings.auth_username,
        secret=settings.jwt_secret,
        expires_minutes=settings.jwt_expire_minutes,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        username=settings.auth_username,
    )


@router.get(
    "/me",
    summary="Verify the Bearer JWT and return the signed-in user",
    response_model=MeResponse,
    responses={401: {"model": Problem, "description": "Missing, invalid, or expired JWT"}},
)
def me(
    settings: SettingsDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> MeResponse:
    if creds is None or creds.scheme.lower() != "bearer":
        raise APIError(
            401,
            "Unauthorized",
            "A valid Bearer JWT is required.",
            "unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = verify_access_token(creds.credentials, settings.jwt_secret)
    except JWTError as exc:
        raise APIError(
            401,
            "Unauthorized",
            str(exc),
            "invalid-token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return MeResponse(username=str(payload["sub"]), exp=int(payload["exp"]))
