"""Engine and session factory; Alembic upgrade on startup.

URLs carry credentials: nothing here logs or prints them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from backend.app.db.url import is_postgres, normalize_database_url

MIGRATIONS = Path(__file__).parent / "migrations"


def make_engine(
    url: str,
    *,
    pool_size: int = 2,
    max_overflow: int = 3,
    pool_recycle: int = 300,
    null_pool: bool = False,
) -> Engine:
    """Create an engine. PostgreSQL URLs use psycopg 3 and a small, pre-pinged pool.

    The pool sizes are ignored for SQLite. ``null_pool`` (one connection per use, closed
    afterwards) suits one-off work such as migrations or ``scripts/check_db.py``.
    """
    url = normalize_database_url(url)
    kwargs: dict[str, Any] = {"future": True, "hide_parameters": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
    elif is_postgres(url):
        kwargs["pool_pre_ping"] = True  # Neon closes idle connections / suspends computes
        if "-pooler" in (make_url(url).host or ""):
            # Neon's pooler is PgBouncer in transaction mode: no server-side prepared statements
            kwargs["connect_args"] = {"prepare_threshold": None}
        if null_pool:
            kwargs["poolclass"] = NullPool
        else:
            kwargs.update(pool_size=pool_size, max_overflow=max_overflow, pool_recycle=pool_recycle)
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(conn: Any, _: Any) -> None:
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if url not in ("sqlite://", "sqlite:///:memory:"):
                cur.execute("PRAGMA journal_mode=WAL")  # API and job workers write concurrently
            cur.close()

    return engine


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def upgrade(engine: Engine) -> None:
    """Run Alembic migrations to head on ``engine``."""
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def upgrade_url(url: str) -> None:
    """Run migrations on a throwaway engine for ``url`` (e.g. Neon's direct URL)."""
    engine = make_engine(url, null_pool=True)
    try:
        upgrade(engine)
    finally:
        engine.dispose()


__all__ = ["make_engine", "session_factory", "upgrade", "upgrade_url"]
