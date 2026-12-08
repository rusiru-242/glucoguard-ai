"""Batch job worker: runs in a process-pool worker (default) or a thread.

Each worker process loads the models once (``init_process``). A job reads its uploaded file,
scores it in chunks of ``BATCH_CHUNK_ROWS`` rows (progress is written to the database after
each chunk), writes the results, stores the per-row outputs and deletes the uploaded file
(unless ``STORE_INPUTS=true``). Failures record the exception type only: messages can hold
patient values.
"""

from __future__ import annotations

import contextlib
import ctypes
import gc
import shutil
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from backend.app.db.models import BatchJob, utcnow
from backend.app.db.session import make_engine, session_factory
from backend.app.db.store import RecordStore
from backend.app.log import get_api_logger, log_event
from backend.app.services import batch
from backend.app.services.disclaimer import PUBLIC_DEMO_NOTICE
from backend.app.services.export import escape_formulas
from backend.app.services.registry import ModelRegistry, ModulePaths
from shared.utilities.io import read_table

log = get_api_logger("jobs")
INPUT_STEM = "input"
RESULTS_PARQUET = "results.parquet"
RESULTS_CSV = "results.csv"
RESULTS_XLSX = "results.xlsx"


@dataclass(frozen=True)
class WorkerConfig:
    """Everything a worker process needs (picklable)."""

    database_url: str
    project_root: Path
    module_paths: dict[str, ModulePaths] | None
    jobs_dir: Path
    chunk_rows: int
    results_ttl_hours: float
    store_inputs: bool
    db_pool_size: int = 2
    db_max_overflow: int = 3
    db_pool_recycle_seconds: int = 300
    public_demo: bool = False
    gc_after_jobs: bool = False


def with_notice(results: pd.DataFrame, public_demo: bool) -> pd.DataFrame:
    """Downloads of a public deployment carry the demo notice as a last column on every row."""
    if not public_demo:
        return results
    return results.assign(notice=PUBLIC_DEMO_NOTICE)


@dataclass
class WorkerContext:
    registry: ModelRegistry
    sessions: sessionmaker[Session]
    config: WorkerConfig


_CONTEXT: WorkerContext | None = None


def set_context(ctx: WorkerContext) -> None:
    """Thread mode: share the API's registry and sessions."""
    global _CONTEXT
    _CONTEXT = ctx


def init_process(config: WorkerConfig) -> None:
    """Process-pool initializer: load and hash-check the models once per worker process."""
    reg = ModelRegistry.load(config.project_root, config.module_paths)
    reg.warm()
    engine = make_engine(
        config.database_url,
        pool_size=config.db_pool_size,
        max_overflow=config.db_max_overflow,
        pool_recycle=config.db_pool_recycle_seconds,
    )
    set_context(WorkerContext(reg, session_factory(engine), config))


def job_dir(jobs_dir: Path, job_id: str) -> Path:
    return jobs_dir / job_id


def input_path(jobs_dir: Path, job_id: str, file_type: str) -> Path:
    return job_dir(jobs_dir, job_id) / f"{INPUT_STEM}.{file_type}"


def _update(sessions: sessionmaker[Session], job_id: str, **values: Any) -> None:
    with sessions.begin() as s:
        job = s.get(BatchJob, job_id)
        if job is not None:
            for k, v in values.items():
                setattr(job, k, v)


def _row_dicts(df: pd.DataFrame) -> list[dict[str, Any]]:
    clean = df.astype(object).where(pd.notna(df), None)
    return list(clean.to_dict(orient="records"))


def release_memory() -> None:
    """Collect garbage and, on Linux (glibc), return freed heap pages to the OS.

    After a batch job the results frames and SHAP arrays are garbage; without the trim glibc
    keeps the pages, so the process's resident size stays at the job's peak.
    """
    gc.collect()
    if sys.platform.startswith("linux"):
        with contextlib.suppress(OSError, AttributeError):
            ctypes.CDLL("libc.so.6").malloc_trim(0)


def process_job(job_id: str) -> str:
    """Run one job to ``done`` or ``failed``; returns the final status."""
    try:
        return _process_job(job_id)
    finally:
        if _CONTEXT is not None and _CONTEXT.config.gc_after_jobs:
            release_memory()


def _process_job(job_id: str) -> str:
    ctx = _CONTEXT
    if ctx is None:
        raise RuntimeError("worker context not initialised")
    cfg, sessions = ctx.config, ctx.sessions
    with sessions() as s:
        job = s.get(BatchJob, job_id)
        if job is None or job.status != "queued":
            return job.status if job else "missing"
        module, explain, options, file_type = (
            job.module,
            job.explain,
            dict(job.options),
            job.file_type,
        )
    store = RecordStore(sessions, cfg.store_inputs)
    src = input_path(cfg.jobs_dir, job_id, file_type)
    _update(sessions, job_id, status="running", started_at=utcnow())
    log_event(log, "job started", job_id=job_id, module=module)
    try:
        df = read_table(src)
        total = len(df)
        _update(sessions, job_id, rows_total=total)
        parts: list[pd.DataFrame] = []
        errors: list[dict[str, Any]] = []
        missing_required: dict[str, int] = {}
        code = batch.MODULE_CODES[module]
        versions = (
            ctx.registry.versions(code)
            if code != "combined"
            else {
                **ctx.registry.versions("A"),
                **ctx.registry.versions("B"),
                **ctx.registry.versions("C"),
            }
        )
        if code == "B":
            versions = ctx.registry.versions(
                "B",
                bool(options.get("include_research_models")),
                bool(options.get("include_exploratory")),
            )
        for start in range(0, max(total, 1), cfg.chunk_rows):
            chunk = df.iloc[start : start + cfg.chunk_rows]
            if len(chunk) == 0:
                break
            res = batch.run_chunk(ctx.registry, module, chunk, explain, options, offset=start)
            parts.append(res.results)
            errors += res.errors
            for m, n in res.missing_required.items():
                missing_required[m] = missing_required.get(m, 0) + n
            inputs = _row_dicts(chunk) if cfg.store_inputs else None
            store.save_batch_rows(job_id, module, _row_dicts(res.results), versions, inputs)
            done = start + len(chunk)
            so_far = _concat(parts)
            _update(
                sessions,
                job_id,
                rows_done=done,
                progress=round(100.0 * done / total, 1) if total else 100.0,
                counts=batch.status_counts(module, so_far),
            )
        results = _concat(parts) if parts else pd.DataFrame()
        out_dir = job_dir(cfg.jobs_dir, job_id)
        results.to_parquet(out_dir / RESULTS_PARQUET, index=False)
        escape_formulas(with_notice(results, cfg.public_demo)).to_csv(
            out_dir / RESULTS_CSV, index=False
        )
        if not cfg.store_inputs:
            src.unlink(missing_ok=True)
        now = utcnow()
        _update(
            sessions,
            job_id,
            status="done",
            progress=100.0,
            finished_at=now,
            expires_at=now + timedelta(hours=cfg.results_ttl_hours),
            counts=batch.status_counts(module, results) if len(results) else {},
            summary=(
                batch.summary(module, results, missing_required) if len(results) else {"rows": 0}
            ),
            errors_summary=batch.errors_summary(errors),
            model_versions=versions,
        )
        store.audit(
            "JOB done",
            None,
            module,
            None,
            total,
            _flat_counts(batch.status_counts(module, results)) if len(results) else {},
            job_id,
        )
        log_event(log, "job done", job_id=job_id, module=module, rows=total)
        return "done"
    except Exception as exc:  # noqa: BLE001 - every failure must end the job
        now = utcnow()
        _update(
            sessions,
            job_id,
            status="failed",
            finished_at=now,
            expires_at=now + timedelta(hours=cfg.results_ttl_hours),
            failure_reason=f"processing failed ({type(exc).__name__}); please check the file "
            "against the template and upload again",
        )
        if not cfg.store_inputs:
            src.unlink(missing_ok=True)
        store.audit("JOB failed", None, module, None, None, {}, job_id)
        log_event(log, "job failed", job_id=job_id, module=module, error_type=type(exc).__name__)
        return "failed"


def _concat(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """Chunks -> one frame whose dtypes do not depend on where the chunk boundaries fall
    (a column that is all-missing in one chunk must not change the result's dtype)."""
    return pd.concat([p.astype(object) for p in parts], ignore_index=True).infer_objects()


def _flat_counts(counts: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for k, v in counts.items():
        if isinstance(v, dict):
            out |= {f"{k}:{s}": int(n) for s, n in v.items()}
        else:
            out[k] = int(v)
    return out


def remove_job_files(jobs_dir: Path, job_id: str) -> None:
    shutil.rmtree(job_dir(jobs_dir, job_id), ignore_errors=True)


__all__ = [
    "RESULTS_CSV",
    "RESULTS_PARQUET",
    "RESULTS_XLSX",
    "WorkerConfig",
    "WorkerContext",
    "init_process",
    "input_path",
    "job_dir",
    "process_job",
    "remove_job_files",
    "set_context",
]
