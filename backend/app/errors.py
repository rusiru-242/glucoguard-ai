"""Problem-details (RFC 9457 style) errors: ``{type, title, status, detail, field_errors}``.

Every error the API returns has this shape, with ``Content-Type: application/problem+json``.
Field errors list locations and messages only, never the submitted values.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.log import get_api_logger, request_id_var

PROBLEM_JSON = "application/problem+json"
TYPE_BASE = "https://glucoguard.example/problems/"  # documentation anchor, not a live URL
log = get_api_logger("errors")


class FieldError(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str | None = None
    field_errors: list[FieldError] = []
    request_id: str | None = None


class APIError(Exception):
    """An error with a problem type, raised by routers and services."""

    def __init__(
        self,
        status: int,
        title: str,
        detail: str | None = None,
        type_: str = "about:blank",
        field_errors: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail or title)
        self.status = status
        self.title = title
        self.detail = detail
        self.type = type_
        self.field_errors = field_errors or []
        self.headers = headers


def field_errors(errors: list[Any], prefix: tuple[str | int, ...] = ()) -> list[dict[str, Any]]:
    """Pydantic errors -> ``[{loc, msg, type}]`` without the ``input`` values."""
    out = []
    for e in errors:
        loc = [*prefix, *[x for x in e.get("loc", ()) if x != "body"]]
        out.append({"loc": loc, "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))})
    return out


def problem(
    status: int,
    title: str,
    detail: str | None = None,
    type_: str = "about:blank",
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = {
        "type": type_ if type_ == "about:blank" else TYPE_BASE + type_,
        "title": title,
        "status": status,
        "detail": detail,
        "field_errors": errors or [],
        "request_id": request_id_var.get(),
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def _api_error(_: Request, exc: APIError) -> JSONResponse:
        return problem(exc.status, exc.title, exc.detail, exc.type, exc.field_errors, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return problem(
            422,
            "Invalid request",
            "The request failed validation; see field_errors.",
            "validation-error",
            field_errors(list(exc.errors())),
        )

    @app.exception_handler(ValidationError)
    async def _pydantic(_: Request, exc: ValidationError) -> JSONResponse:
        return problem(
            422,
            "Invalid input",
            "The input failed validation; see field_errors.",
            "validation-error",
            field_errors(list(exc.errors())),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        title = {404: "Not found", 405: "Method not allowed"}.get(exc.status_code, "HTTP error")
        headers = dict(exc.headers) if exc.headers else None
        return problem(exc.status_code, title, str(exc.detail), headers=headers)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled error", extra={"fields": {"error_type": type(exc).__name__}})
        return problem(500, "Internal server error", "An unexpected error occurred.")


__all__ = [
    "PROBLEM_JSON",
    "APIError",
    "Problem",
    "field_errors",
    "install_error_handlers",
    "problem",
]
