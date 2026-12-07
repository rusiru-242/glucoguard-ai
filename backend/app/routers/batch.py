"""Batch predictions: upload a CSV / XLSX file, poll the job, download the results."""

from __future__ import annotations

import io
import uuid
from typing import Annotated, Any, Literal

import pandas as pd
from fastapi import APIRouter, File, Path, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from backend.app.config import API_PREFIX
from backend.app.db.models import BatchJob
from backend.app.db.store import endpoint_of, request_id_of
from backend.app.deps import RegistryDep, SettingsDep
from backend.app.errors import APIError, Problem
from backend.app.jobs import worker
from backend.app.schemas.jobs import Job, JobAccepted, JobSummary
from backend.app.services import templates as tpl
from backend.app.services.batch import MODULE_CODES, combined_flats
from backend.app.services.disclaimer import DISCLAIMER, PUBLIC_DEMO_NOTICE
from backend.app.services.export import escape_formulas
from backend.app.services.uploads import (
    check_columns,
    check_content,
    check_xlsx_safety,
    file_type,
    read_upload,
    save_limited,
)

router = APIRouter(prefix="/batch", tags=["batch"])
Module = Literal["early-detection", "complications", "readmission", "combined"]
JobId = Path(pattern=r"^[0-9a-f]{32}$", description="Job id from POST /batch/{module}")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem, "description": "Missing or wrong X-API-Key"},
    413: {"model": Problem, "description": "File larger than MAX_UPLOAD_MB"},
    415: {"model": Problem, "description": "Not a .csv / .xlsx file, or content does not match"},
    422: {
        "model": Problem,
        "description": "Unreadable, empty, too many rows, no known "
        "columns, or explain=all over the Module C cap",
    },
}


def _links(job_id: str) -> dict[str, str]:
    base = f"{API_PREFIX}/batch/jobs/{job_id}"
    return {
        "status": base,
        "results_csv": f"{base}/results?format=csv",
        "results_xlsx": f"{base}/results?format=xlsx",
        "summary": f"{base}/summary",
    }


def _module_rows(module: str, df: pd.DataFrame) -> int:
    """Rows Module C would score (the explain=all cap applies to these)."""
    if MODULE_CODES[module] == "C":
        return len(df)
    if MODULE_CODES[module] == "combined":
        return sum(f["encounter"] is not None for f in combined_flats(df))
    return 0


@router.post(
    "/{module}",
    status_code=202,
    summary="Upload a CSV / XLSX file for batch prediction (returns a job id)",
    response_model=JobAccepted,
    responses=ERRORS,
)
async def upload(
    request: Request,
    module: Module,
    settings: SettingsDep,
    reg: RegistryDep,
    file: Annotated[UploadFile, File(description="CSV or XLSX in the template's format")],
    explain: Annotated[
        Literal["none", "high_risk", "all"] | None,
        Query(
            description="Top-3 explanation columns: none, only high-risk rows, or all rows "
            "(Module C: at most EXPLAIN_ALL_MAX_ROWS_C rows). Default: BATCH_EXPLAIN_DEFAULT "
            "(high_risk; none with RUNTIME_PROFILE=render-free). GET /limits lists the caps."
        ),
    ] = None,
    include_exploratory: Annotated[bool, Query(description="Module B only")] = False,
    include_research_models: Annotated[bool, Query(description="Module B only")] = False,
) -> JSONResponse:
    """Validates the file (type by extension **and** content, size, rows) and queues a job.
    Poll `GET /batch/jobs/{job_id}`; download results when `status` is `done`. Rows are
    scored independently: a bad row is `invalid` and never stops the batch."""
    store = request.app.state.records
    explain = explain or settings.batch_explain_default
    kind = file_type(file.filename)
    job_id = uuid.uuid4().hex
    jobs_dir = request.app.state.jobs_dir
    path = worker.input_path(jobs_dir, job_id, kind)
    try:
        await save_limited(file, path, settings.max_upload_bytes)
        check_content(path, kind)
        if kind == "xlsx":
            check_xlsx_safety(
                path,
                int(settings.max_xlsx_unpacked_mb * 1024 * 1024),
                settings.max_xlsx_cells,
                settings.max_upload_columns,
            )
        df = read_upload(path)
        check_columns(df, settings.max_upload_columns)
        known = set(tpl.columns(module))
        if len(df) == 0:
            raise APIError(422, "No rows", "The file has a header but no data rows.", "empty-file")
        if not known & {str(c) for c in df.columns}:
            raise APIError(
                422,
                "No recognised columns",
                f"None of the file's columns are {module} fields; use GET /templates/{module}.csv.",
                "no-columns",
            )
        if len(df) > settings.max_batch_rows:
            raise APIError(
                422,
                "Too many rows",
                f"The file has {len(df)} rows; the limit is {settings.max_batch_rows}.",
                "row-limit",
            )
        c_rows = _module_rows(module, df)
        cap = settings.explain_high_risk_max_rows
        if explain == "high_risk" and cap is not None and len(df) > cap:
            raise APIError(
                422,
                "Too many rows for explain=high_risk",
                f"On this deployment explain=high_risk is limited to files of {cap} rows; this "
                f"file has {len(df)}. Use explain=none, or split the file.",
                "explain-cap",
            )
        if explain == "all" and c_rows and not settings.explain_all_c_enabled:
            raise APIError(
                422,
                "explain=all is not available for readmission rows",
                "On this deployment (free-plan memory) explain=all is disabled for files with "
                "readmission (Module C) rows. Use explain=high_risk"
                + (f" (files of up to {cap} rows)" if cap is not None else "")
                + " or explain=none.",
                "explain-disabled",
            )
        if explain == "all" and c_rows > settings.explain_all_max_rows_c:
            raise APIError(
                422,
                "Too many rows for explain=all",
                f"explain=all is limited to {settings.explain_all_max_rows_c} readmission "
                f"(Module C) rows; this file has {c_rows}. Use explain=high_risk or none, or "
                "split the file.",
                "explain-cap",
            )
    except APIError as exc:
        worker.remove_job_files(jobs_dir, job_id)
        store.audit(
            endpoint_of(request), request_id_of(request), MODULE_CODES[module], exc.status, None, {}
        )
        raise
    options = {}
    if MODULE_CODES[module] == "B":
        options = {
            "include_exploratory": include_exploratory,
            "include_research_models": include_research_models,
        }
    with request.app.state.sessions.begin() as s:
        s.add(
            BatchJob(
                id=job_id,
                module=module,
                status="queued",
                explain=explain,
                options=options,
                file_type=kind,
                rows_total=len(df),
                request_id=request_id_of(request),
            )
        )
    store.audit(
        endpoint_of(request), request_id_of(request), MODULE_CODES[module], 202, len(df), {}, job_id
    )
    request.app.state.runner.submit(job_id)
    body = {"job_id": job_id, "status": "queued", "rows": len(df), "links": _links(job_id)}
    return JSONResponse(body, status_code=202, headers={"Location": _links(job_id)["status"]})


def _job(request: Request, job_id: str) -> BatchJob:
    with request.app.state.sessions() as s:
        job = s.get(BatchJob, job_id)
    if job is None:
        raise APIError(404, "Job not found", f"No job {job_id}.", "not-found")
    return job


@router.get("/jobs/{job_id}", summary="Job status, progress and counts", response_model=Job)
def job_status(request: Request, job_id: str = JobId) -> dict[str, Any]:
    job = _job(request, job_id)
    return {
        "job_id": job.id,
        "module": job.module,
        "status": job.status,
        "explain": job.explain,
        "progress": job.progress,
        "rows_total": job.rows_total,
        "rows_done": job.rows_done,
        "counts": job.counts,
        "errors_summary": job.errors_summary,
        "failure_reason": job.failure_reason,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "expires_at": job.expires_at,
        "results_available": job.status == "done" and job.results_deleted_at is None,
        "model_versions": job.model_versions,
        "links": _links(job.id),
    }


def _results_ready(request: Request, job: BatchJob) -> None:
    if job.status != "done":
        raise APIError(409, "Results not ready", f"The job is {job.status}.", "not-ready")
    if job.results_deleted_at is not None:
        raise APIError(
            410,
            "Results deleted",
            "Results are deleted RESULTS_TTL_HOURS after the job finishes; upload the file again.",
            "results-expired",
        )


@router.get(
    "/jobs/{job_id}/results",
    summary="Download results: per-row status, probabilities, risk categories, flags, top-3",
    response_class=FileResponse,
    responses={
        200: {"content": {"text/csv": {}, XLSX: {}}},
        409: {"model": Problem},
        410: {"model": Problem},
    },
)
def job_results(
    request: Request,
    job_id: str = JobId,
    format: Annotated[Literal["csv", "xlsx"], Query()] = "csv",  # noqa: A002
) -> FileResponse:
    job = _job(request, job_id)
    _results_ready(request, job)
    d = worker.job_dir(request.app.state.jobs_dir, job_id)
    if format == "csv":
        path, media = d / worker.RESULTS_CSV, "text/csv"
    else:
        path, media = d / worker.RESULTS_XLSX, XLSX
        if not path.exists():  # built on first request from the stored results
            _write_xlsx(d, job, request.app.state.settings.public_demo)
    request.app.state.records.audit(
        endpoint_of(request), request_id_of(request), job.module, 200, job.rows_total, {}, job_id
    )
    return FileResponse(
        path, media_type=media, filename=f"glucoguard_{job.module}_{job_id[:8]}_results.{format}"
    )


def _write_xlsx(d: Any, job: BatchJob, public_demo: bool) -> None:
    res = worker.with_notice(pd.read_parquet(d / worker.RESULTS_PARQUET), public_demo)
    buf = io.BytesIO()
    notes = [DISCLAIMER, f"module: {job.module}", f"explain: {job.explain}"]
    if public_demo:
        notes.insert(0, PUBLIC_DEMO_NOTICE)
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        escape_formulas(res).to_excel(xw, sheet_name="results", index=False)
        pd.DataFrame({"note": notes}).to_excel(xw, sheet_name="about", index=False)
    tmp = d / (worker.RESULTS_XLSX + ".tmp")
    tmp.write_bytes(buf.getvalue())
    tmp.replace(d / worker.RESULTS_XLSX)


@router.get(
    "/jobs/{job_id}/summary",
    summary="Counts per module and risk tier (for charts)",
    response_model=JobSummary,
)
def job_summary(request: Request, job_id: str = JobId) -> dict[str, Any]:
    job = _job(request, job_id)
    if job.status != "done":
        raise APIError(409, "Summary not ready", f"The job is {job.status}.", "not-ready")
    return {
        "job_id": job.id,
        "module": job.module,
        "status": job.status,
        "disclaimer": DISCLAIMER,
        "explain": job.explain,
        "model_versions": job.model_versions,
        "summary": job.summary,
    }
