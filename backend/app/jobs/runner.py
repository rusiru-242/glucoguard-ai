"""Job runner: a process pool (default) or thread pool; no external queue.

Jobs are rows in ``batch_jobs``. On startup, jobs left ``queued`` or ``running`` by a previous
process are marked ``failed`` with a reason (their worker is gone). A cleanup task deletes
results files once ``expires_at`` (finish + ``RESULTS_TTL_HOURS``) has passed.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import multiprocessing
from concurrent.futures import Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.db.models import BatchJob, utcnow
from backend.app.jobs.worker import (
    WorkerConfig,
    WorkerContext,
    init_process,
    process_job,
    remove_job_files,
    set_context,
)
from backend.app.log import get_api_logger, log_event
from backend.app.services.registry import ModelRegistry

log = get_api_logger("jobs")
RESTART_REASON = "the server restarted before this job finished; please upload the file again"


class JobRunner:
    def __init__(
        self,
        config: WorkerConfig,
        sessions: sessionmaker[Session],
        registry: ModelRegistry,
        mode: str = "process",
        workers: int = 2,
    ) -> None:
        self.config = config
        self.sessions = sessions
        self.mode = mode
        self.futures: dict[str, Future[str]] = {}
        if mode == "process":
            # spawn, not Linux's default fork: the API process runs threads (event loop, DB
            # pool), and forking a threaded process can deadlock. Spawn is what Windows uses,
            # where the pool was developed; each worker loads the models in init_process.
            self.executor: Executor = ProcessPoolExecutor(
                max_workers=workers,
                initializer=init_process,
                initargs=(config,),
                mp_context=multiprocessing.get_context("spawn"),
            )
        else:
            set_context(WorkerContext(registry, sessions, config))
            self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="job")

    def submit(self, job_id: str) -> Future[str]:
        fut = self.executor.submit(process_job, job_id)
        self.futures[job_id] = fut
        fut.add_done_callback(functools.partial(self._done, job_id))
        return fut

    def _done(self, job_id: str, fut: Future[str]) -> None:
        self.futures.pop(job_id, None)
        exc = fut.exception()
        if exc is not None:  # the worker itself died (e.g. could not load the models)
            with self.sessions.begin() as s:
                job = s.get(BatchJob, job_id)
                if job is not None and job.status in ("queued", "running"):
                    job.status = "failed"
                    job.finished_at = utcnow()
                    job.failure_reason = f"worker error ({type(exc).__name__})"
            log_event(log, "job worker error", job_id=job_id, error_type=type(exc).__name__)

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)


def fail_interrupted(sessions: sessionmaker[Session]) -> int:
    """Mark jobs a previous process left queued / running as failed (called on startup)."""
    with sessions.begin() as s:
        jobs = s.scalars(select(BatchJob).where(BatchJob.status.in_(("queued", "running")))).all()
        now = utcnow()
        for job in jobs:
            job.status = "failed"
            job.failure_reason = RESTART_REASON
            job.finished_at = now
            job.expires_at = now
        if jobs:
            log_event(log, "interrupted jobs marked failed", jobs=len(jobs))
        return len(jobs)


def cleanup_expired(
    sessions: sessionmaker[Session], jobs_dir: Path, now: datetime | None = None
) -> int:
    """Delete results files of finished jobs whose ``expires_at`` has passed."""
    now = now or utcnow()
    with sessions.begin() as s:
        jobs = s.scalars(
            select(BatchJob).where(
                BatchJob.status.in_(("done", "failed")),
                BatchJob.results_deleted_at.is_(None),
                BatchJob.expires_at.is_not(None),
            )
        ).all()
        n = 0
        for job in jobs:
            exp = job.expires_at
            if exp is not None and exp.tzinfo is None:  # SQLite returns naive UTC datetimes
                exp = exp.replace(tzinfo=now.tzinfo)
            if exp is not None and exp <= now:
                remove_job_files(jobs_dir, job.id)
                job.results_deleted_at = now
                n += 1
    if n:
        log_event(log, "expired results deleted", jobs=n)
    return n


async def cleanup_loop(sessions: sessionmaker[Session], jobs_dir: Path, minutes: float) -> None:
    while True:
        with contextlib.suppress(Exception):
            await asyncio.to_thread(cleanup_expired, sessions, jobs_dir)
        await asyncio.sleep(max(minutes, 0.1) * 60)


__all__ = ["RESTART_REASON", "JobRunner", "cleanup_expired", "cleanup_loop", "fail_interrupted"]
