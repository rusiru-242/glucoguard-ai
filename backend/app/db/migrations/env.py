"""Alembic environment.

Uses the connection passed by ``session.upgrade``; otherwise ``sqlalchemy.url`` from the
ini file or, if empty, DATABASE_URL_DIRECT (Neon direct URL) and then DATABASE_URL.
URLs carry credentials: never log or print them.
"""

from __future__ import annotations

from alembic import context

from backend.app.db.models import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from backend.app.config import Settings
    from backend.app.db.url import migration_url

    return migration_url(Settings())


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()
        return
    from backend.app.db.session import make_engine

    # Engine built directly (not via the ini file): '%' in an encoded password would
    # break configparser interpolation.
    engine = make_engine(_url(), null_pool=True)
    try:
        with engine.connect() as conn:
            context.configure(
                connection=conn, target_metadata=target_metadata, render_as_batch=True
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
