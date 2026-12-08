"""GlucoGuard AI API (research prototype - not for clinical diagnosis).

``create_app()`` builds the app; ``scripts/run_api.py`` serves it with uvicorn's factory mode
(``backend.app.main:create_app``), so importing this module never loads models.

Startup loads every model once (``ModelRegistry``). With ``FAIL_FAST=true`` (default) a missing
or changed model stops startup; otherwise the API starts and ``GET /ready`` reports why it is
not ready.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import API_PREFIX, Settings, get_settings
from backend.app.db.session import make_engine, session_factory, upgrade, upgrade_url
from backend.app.db.store import RecordStore
from backend.app.db.url import migration_url
from backend.app.deps import require_api_key, require_jwt
from backend.app.errors import install_error_handlers
from backend.app.frontend import mount_frontend
from backend.app.jobs.runner import JobRunner, cleanup_expired, cleanup_loop, fail_interrupted
from backend.app.jobs.worker import WorkerConfig
from backend.app.log import get_api_logger, log_event, setup_api_logging
from backend.app.middleware import RequestIdMiddleware
from backend.app.routers import auth, batch, combined, models, predict, reports, system, templates
from backend.app.security import RateLimitMiddleware, SecurityHeadersMiddleware
from backend.app.services.registry import ModelRegistry, ModulePaths, RegistryError

DESCRIPTION = """
**Research prototype - not a clinical diagnosis tool.** Estimates come from models trained on
NHANES survey data (Modules A and B, cross-sectional associations) and 1999-2008 US hospital
data (Module C). They do not diagnose any condition and do not replace clinical judgement.

Three modules: **A** early detection (adults without diagnosed diabetes), **B** complication
associations (adults with diagnosed diabetes), **C** 30-day readmission at discharge.
Every prediction response carries a `disclaimer` and the `model_versions` it used.
"""
TAGS = [
    {"name": "system", "description": "Liveness and readiness"},
    {"name": "auth", "description": "JWT authentication (login and current user)"},
    {"name": "reports", "description": "Account-scoped saved patient and batch reports"},
    {"name": "models", "description": "Served models, evaluation and global explanations"},
    {"name": "module A - early detection", "description": "Screening estimate (not a diagnosis)"},
    {"name": "module B - complications", "description": "Complication associations"},
    {"name": "module C - readmission", "description": "30-day readmission at discharge"},
    {"name": "combined", "description": "One patient, routed to A, B and C"},
    {"name": "batch", "description": "CSV / Excel upload, asynchronous jobs"},
    {"name": "templates", "description": "Batch upload templates"},
]
log = get_api_logger("app")


def create_app(
    settings: Settings | None = None,
    registry: ModelRegistry | None = None,
    module_paths: dict[str, ModulePaths] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    setup_api_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_recycle=settings.db_pool_recycle_seconds,
        )
        if settings.auto_migrate:
            target = migration_url(settings)  # refuses a direct URL for another database
            if settings.database_url_direct:
                upgrade_url(target)  # Neon: migrate over the direct URL
            else:
                upgrade(engine)
        app.state.engine = engine
        app.state.sessions = session_factory(engine)
        app.state.records = RecordStore(app.state.sessions, settings.store_inputs)
        app.state.registry = registry
        app.state.registry_error = None
        if app.state.registry is None:
            try:
                app.state.registry = ModelRegistry.load(
                    settings.project_root,
                    module_paths,
                    lazy_research=settings.lazy_research_models,
                    explain_n_jobs=1 if settings.explain_in_process else None,
                )
            except RegistryError as exc:
                if settings.fail_fast:
                    raise
                app.state.registry_error = str(exc)
                log_event(log, "models not loaded", error_type=type(exc).__name__)
        jobs_dir = settings.jobs_dir
        if not jobs_dir.is_absolute():
            jobs_dir = settings.project_root / jobs_dir
        jobs_dir.mkdir(parents=True, exist_ok=True)
        app.state.jobs_dir = jobs_dir
        fail_interrupted(app.state.sessions)
        cleanup_expired(app.state.sessions, jobs_dir)
        app.state.runner = None
        cleanup_task = None
        if app.state.registry is not None:
            app.state.registry.warm()
            log_event(
                log,
                "models loaded",
                models=len(app.state.registry.all_versions()),
                profile=settings.runtime_profile,
            )
            config = WorkerConfig(
                database_url=settings.database_url,
                project_root=settings.project_root,
                module_paths=module_paths,
                jobs_dir=jobs_dir,
                chunk_rows=settings.batch_chunk_rows,
                results_ttl_hours=settings.results_ttl_hours,
                store_inputs=settings.store_inputs,
                public_demo=settings.public_demo,
                db_pool_size=settings.db_pool_size,
                db_max_overflow=settings.db_max_overflow,
                db_pool_recycle_seconds=settings.db_pool_recycle_seconds,
                gc_after_jobs=settings.gc_after_jobs,
            )
            app.state.runner = JobRunner(
                config,
                app.state.sessions,
                app.state.registry,
                settings.job_executor,
                settings.job_workers,
            )
            cleanup_task = asyncio.create_task(
                cleanup_loop(app.state.sessions, jobs_dir, settings.cleanup_interval_minutes)
            )
        yield
        if cleanup_task is not None:
            cleanup_task.cancel()
        if app.state.runner is not None:
            app.state.runner.shutdown()
        engine.dispose()

    app = FastAPI(
        title="GlucoGuard AI API",
        version="1.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=f"{API_PREFIX}/redoc",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    app.state.settings = settings
    install_error_handlers(app)
    # order: the last added runs first. RequestId (outermost) logs every response, including
    # 429s; security headers apply to all of them; CORS wraps the limiter so a browser can
    # read a 429.
    if settings.rate_limit_enabled:
        app.add_middleware(
            RateLimitMiddleware,
            per_minute=settings.rate_limit_per_minute,
            batch_per_minute=settings.rate_limit_batch_per_minute,
            trust_proxy_headers=settings.trust_proxy_headers,
            trusted_proxy_hops=settings.trusted_proxy_hops,
        )
    # none in a same-origin deployment (the API serves the frontend): no CORS at all
    if settings.cors_origin_list or settings.cors_origin_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_origin_regex=settings.cors_origin_regex,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Request-ID"],
            expose_headers=["X-Request-ID", "Content-Disposition", "Retry-After"],
        )
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.hsts)
    app.add_middleware(RequestIdMiddleware)

    app.include_router(system.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(reports.router, prefix=API_PREFIX)
    protected = [Depends(require_api_key), Depends(require_jwt)]
    routers: list[APIRouter] = [
        models.router,
        predict.router,
        combined.router,
        templates.router,
        batch.router,
    ]
    for r in routers:
        app.include_router(r, prefix=API_PREFIX, dependencies=protected)
    if settings.frontend_dist is not None:  # last: API routes always match first
        mount_frontend(app, settings.frontend_dist)
    return app


__all__ = ["create_app"]
