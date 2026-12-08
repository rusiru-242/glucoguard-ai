"""Account-scoped saved reports (individual patient assessments & batch analyses).

All endpoints require a valid Bearer JWT from ``POST /api/v1/auth/login`` and strictly scope
reads, writes, and deletes to the authenticated username (``payload["sub"]``).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.app.auth import JWTError, verify_access_token
from backend.app.db.models import SavedReport, utcnow
from backend.app.deps import SettingsDep
from backend.app.errors import APIError, Problem

router = APIRouter(prefix="/reports", tags=["reports"])
_bearer = HTTPBearer(auto_error=False)
ReportId = Path(pattern=r"^[A-Za-z0-9._-]{1,64}$", description="Report identifier")
ReportKind = Literal["patient", "batch"]


class SavedReportUpsert(BaseModel):
    kind: ReportKind
    saved: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)


class SavedReportPatch(BaseModel):
    saved: bool | None = None
    payload: dict[str, Any] | None = None


class SavedReportOut(BaseModel):
    id: str
    username: str
    kind: ReportKind
    saved: bool
    payload: dict[str, Any]
    created_at: str
    updated_at: str


class SavedReportList(BaseModel):
    items: list[SavedReportOut]


def _current_user(
    settings: SettingsDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> str:
    if creds is None or creds.scheme.lower() != "bearer":
        raise APIError(
            401,
            "Unauthorized",
            "A valid Bearer JWT is required to access saved reports.",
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
    return str(payload["sub"])


CurrentUser = Annotated[str, Depends(_current_user)]


def _to_out(row: SavedReport) -> SavedReportOut:
    kind: ReportKind = "batch" if row.kind == "batch" else "patient"
    return SavedReportOut(
        id=row.id,
        username=row.username,
        kind=kind,
        saved=bool(row.saved),
        payload=dict(row.payload or {}),
        created_at=row.created_at.isoformat(),
        updated_at=row.updated_at.isoformat(),
    )


@router.get(
    "",
    summary="List saved patient and batch reports for the signed-in account",
    response_model=SavedReportList,
    responses={401: {"model": Problem, "description": "Missing or invalid JWT"}},
)
def list_reports(
    request: Request,
    username: CurrentUser,
    kind: Annotated[ReportKind | None, Query(description="Filter by patient or batch")] = None,
) -> SavedReportList:
    with request.app.state.sessions() as db:
        stmt = (
            select(SavedReport)
            .where(SavedReport.username == username)
            .order_by(SavedReport.updated_at.desc())
        )
        if kind is not None:
            stmt = stmt.where(SavedReport.kind == kind)
        rows = db.scalars(stmt).all()
    return SavedReportList(items=[_to_out(r) for r in rows])


@router.put(
    "/{report_id}",
    summary="Create or update a saved report for the signed-in account",
    response_model=SavedReportOut,
    responses={
        401: {"model": Problem, "description": "Missing or invalid JWT"},
        403: {"model": Problem, "description": "Report belongs to another account"},
    },
)
def upsert_report(
    request: Request,
    username: CurrentUser,
    body: SavedReportUpsert,
    report_id: str = ReportId,
) -> SavedReportOut:
    now = utcnow()
    with request.app.state.sessions() as db:
        existing = db.get(SavedReport, report_id)
        if existing is not None:
            if existing.username != username:
                raise APIError(
                    403,
                    "Forbidden",
                    "This report belongs to another account.",
                    "forbidden",
                )
            existing.kind = body.kind
            existing.saved = body.saved
            existing.payload = body.payload
            existing.updated_at = now
            db.commit()
            db.refresh(existing)
            return _to_out(existing)
        row = SavedReport(
            id=report_id,
            username=username,
            kind=body.kind,
            saved=body.saved,
            payload=body.payload,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return _to_out(row)


@router.patch(
    "/{report_id}",
    summary="Update saved flag or payload for a report owned by the signed-in account",
    response_model=SavedReportOut,
    responses={
        401: {"model": Problem, "description": "Missing or invalid JWT"},
        404: {"model": Problem, "description": "Report not found"},
    },
)
def patch_report(
    request: Request,
    username: CurrentUser,
    body: SavedReportPatch,
    report_id: str = ReportId,
) -> SavedReportOut:
    with request.app.state.sessions() as db:
        row = db.get(SavedReport, report_id)
        if row is None or row.username != username:
            raise APIError(404, "Not found", f"Report {report_id!r} not found.", "not-found")
        if body.saved is not None:
            row.saved = body.saved
        if body.payload is not None:
            row.payload = body.payload
        row.updated_at = utcnow()
        db.commit()
        db.refresh(row)
        return _to_out(row)


@router.delete(
    "/{report_id}",
    status_code=204,
    summary="Delete a saved report owned by the signed-in account",
    responses={
        401: {"model": Problem, "description": "Missing or invalid JWT"},
        404: {"model": Problem, "description": "Report not found"},
    },
)
def delete_report(
    request: Request,
    username: CurrentUser,
    report_id: str = ReportId,
) -> Response:
    with request.app.state.sessions() as db:
        row = db.get(SavedReport, report_id)
        if row is None or row.username != username:
            raise APIError(404, "Not found", f"Report {report_id!r} not found.", "not-found")
        db.delete(row)
        db.commit()
    return Response(status_code=204)
