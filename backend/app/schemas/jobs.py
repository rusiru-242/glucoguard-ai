"""Batch job schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "running", "done", "failed"]


class JobLinks(BaseModel):
    status: str
    results_csv: str
    results_xlsx: str
    summary: str


class JobAccepted(BaseModel):
    job_id: str
    status: JobStatus
    rows: int
    links: JobLinks


class Job(BaseModel):
    job_id: str
    module: str
    status: JobStatus
    explain: str
    progress: float = Field(description="Percent of rows processed")
    rows_total: int
    rows_done: int
    counts: dict[str, Any] = Field(
        description="Rows per status (ok / not_applicable / insufficient_data / invalid); "
        "per module for combined jobs"
    )
    errors_summary: dict[str, Any]
    failure_reason: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    expires_at: datetime | None = Field(description="Results files are deleted after this")
    results_available: bool
    model_versions: dict[str, Any]
    links: JobLinks


class JobSummary(BaseModel):
    job_id: str
    module: str
    status: JobStatus
    disclaimer: str
    explain: str
    model_versions: dict[str, Any]
    summary: dict[str, Any] = Field(description="Counts per module, status and risk tier")


__all__ = ["Job", "JobAccepted", "JobLinks", "JobStatus", "JobSummary"]
