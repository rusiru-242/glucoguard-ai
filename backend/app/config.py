"""API settings, read from environment variables (and an optional ``.env`` file).

Every setting has a safe local-development default; see ``.env.example``.
"""

from __future__ import annotations

import re
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.db.url import normalize_database_url
from shared.utilities.paths import get_project_root

API_PREFIX = "/api/v1"

#: Settings of the ``render-free`` runtime profile (Render free web service: 512 MB, 0.1 CPU).
#: A value set explicitly in the environment wins over the profile.
RENDER_FREE: dict[str, Any] = {
    "job_executor": "thread",  # batch jobs reuse the loaded models: no second copy in a pool
    "job_workers": 1,
    "max_batch_rows": 1_000,
    "batch_explain_default": "none",
    "explain_high_risk_max_rows": 200,
    "explain_all_c_enabled": False,  # Module C forest SHAP over many rows: memory and CPU
    "lazy_research_models": True,  # research / exploratory Module B models on first use
    "explain_in_process": True,  # SHAP never in worker processes
    "gc_after_jobs": True,
}
PROFILES: dict[str, dict[str, Any]] = {"default": {}, "render-free": RENDER_FREE}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    env: Literal["development", "test", "production"] = Field(
        "development", validation_alias="GLUCOGUARD_ENV"
    )
    log_level: str = Field("INFO", validation_alias="GLUCOGUARD_LOG_LEVEL")
    # a named set of defaults for a small host (RENDER_FREE above); explicit values win
    runtime_profile: Literal["default", "render-free"] = "default"

    # Models and reports
    project_root: Path = Field(default_factory=get_project_root)
    fail_fast: bool = True  # startup fails if a model cannot be loaded; else /ready is false

    # Database (SQLite for local dev and tests; PostgreSQL, e.g. Neon, in deployment).
    # Both URLs carry credentials: never log or print them.
    database_url: str = "sqlite:///./glucoguard.db"  # app connections (Neon: pooled URL)
    database_url_direct: str | None = None  # migrations (Neon: direct URL); else database_url
    db_pool_size: int = 2  # PostgreSQL only; kept small for Neon's free tier
    db_max_overflow: int = 3
    db_pool_recycle_seconds: int = 300  # Neon suspends idle computes
    auto_migrate: bool = True  # run Alembic migrations to head at startup

    @field_validator("frontend_dist", mode="before")
    @classmethod
    def _empty_dist(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("database_url")
    @classmethod
    def _normalize_url(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("DATABASE_URL is empty")  # message never includes the value
        return normalize_database_url(v)

    @field_validator("database_url_direct")
    @classmethod
    def _normalize_direct_url(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None  # an empty DATABASE_URL_DIRECT= means "not set"
        return normalize_database_url(v)

    # HTTP
    # comma-separated; empty = no CORS (same-origin deployment: the API serves the frontend)
    cors_origins: str = "http://localhost:5180"
    # also allow origins matching this regular expression (e.g. a Vercel project's preview
    # URLs); must be anchored with ^https:// ... $ so it cannot match a longer host
    cors_origin_regex: str | None = None
    # the built React app (frontend/dist) to serve at / with SPA fallback; None = API only
    frontend_dist: Path | None = None
    api_key: str | None = None  # if set, every /api/v1 request needs X-API-Key
    hsts: bool = False  # send Strict-Transport-Security (only when served over HTTPS)

    # JWT authentication (HS256; /api/v1/auth/login issues signed Bearer tokens)
    jwt_secret: str = Field(default_factory=lambda: secrets.token_hex(32))
    jwt_expire_minutes: int = 480
    auth_username: str = "Rusiru"
    auth_password: str = "Rusiru@123"
    auth_required: bool = False  # if true, protected endpoints require a valid Bearer JWT

    # Rate limiting (per client, in-process token buckets; see backend/app/security.py)
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120  # every /api/v1 request except health / ready / docs
    rate_limit_batch_per_minute: int = 10  # POST /batch/{module} uploads (stricter)
    trust_proxy_headers: bool = False  # key clients by X-Forwarded-For (only behind a proxy)
    trusted_proxy_hops: int = 1  # proxies in front of the app that append to X-Forwarded-For

    # Privacy
    # public deployment: batch downloads carry the "do not enter real patient information" notice
    public_demo: bool = False
    store_inputs: bool = False  # persist prediction inputs (off: outputs + patient_id only)
    results_ttl_hours: float = 24.0  # batch results files are deleted after this
    cleanup_interval_minutes: float = 15.0

    # Batch jobs
    max_upload_mb: float = 10.0
    max_batch_rows: int = 50_000
    max_upload_columns: int = 300  # templates have far fewer; protects against very wide files
    max_xlsx_unpacked_mb: float = 100.0  # zip-bomb guard: total uncompressed workbook size
    max_xlsx_cells: int = 5_000_000  # cells in the first sheet, counted before pandas reads it
    explain_all_max_rows_c: int = 1_000  # explain=all cap for Module C rows (forest SHAP is slow)
    explain_all_c_enabled: bool = True  # False: explain=all refused for files with Module C rows
    batch_explain_default: Literal["none", "high_risk", "all"] = "high_risk"  # upload default
    explain_high_risk_max_rows: int | None = None  # explain=high_risk only up to this many rows
    batch_chunk_rows: int = 1_000  # progress is updated after each chunk
    job_executor: Literal["process", "thread"] = "process"
    job_workers: int = 2  # batch process-pool size (the container sets 1: memory)
    jobs_dir: Path = Path("./var/jobs")
    gc_after_jobs: bool = False  # collect garbage (and trim the C heap on Linux) after each job

    # Models
    lazy_research_models: bool = False  # load research / exploratory Module B models on first use
    explain_in_process: bool = False  # True: one explanation worker (EXPLAIN_WORKERS ignored)

    @field_validator("cors_origin_regex")
    @classmethod
    def _anchored_regex(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not (v.startswith("^https://") and v.endswith("$")):
            raise ValueError("CORS_ORIGIN_REGEX must start with ^https:// and end with $")
        re.compile(v)
        return v

    @model_validator(mode="after")
    def _apply_profile(self) -> Settings:
        for name, value in PROFILES[self.runtime_profile].items():
            if name not in self.model_fields_set:
                object.__setattr__(self, name, value)
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)

    @property
    def reports_dir(self) -> Path:
        return self.project_root / "reports"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


__all__ = ["API_PREFIX", "PROFILES", "RENDER_FREE", "Settings", "get_settings"]
