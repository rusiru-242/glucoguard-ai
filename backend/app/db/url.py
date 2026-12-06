"""Database URL helpers. Never log or print a URL: it carries credentials."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.app.config import Settings

PG_DRIVER = "postgresql+psycopg"  # psycopg 3
_PG_SCHEMES = ("postgres://", "postgresql://")


def normalize_database_url(url: str) -> str:
    """Point plain ``postgres://`` / ``postgresql://`` URLs at the psycopg 3 driver.

    Only the scheme changes: user, host, database and the query string (``sslmode``,
    ``channel_binding``, ...) are kept byte for byte. Other URLs (SQLite, an explicit
    ``postgresql+driver://``) are returned unchanged.
    """
    url = url.strip()
    for scheme in _PG_SCHEMES:
        if url.startswith(scheme):
            return f"{PG_DRIVER}://{url[len(scheme) :]}"
    return url


def is_postgres(url: str) -> bool:
    return normalize_database_url(url).startswith("postgresql")


class DatabaseMismatchError(RuntimeError):
    """DATABASE_URL_DIRECT names another database than DATABASE_URL (message has no URL)."""


def _identity(url: str) -> tuple[str, str | None, str | None, str | None]:
    from sqlalchemy import make_url

    u = make_url(normalize_database_url(url))
    host = (u.host or "").replace(
        "-pooler", "", 1
    ) or None  # Neon: pooled host = direct + "-pooler"
    return (u.get_backend_name(), u.username, host, u.database)


def same_database(app_url: str, direct_url: str) -> bool:
    """True if both URLs reach the same database (Neon pooled vs direct host count as one)."""
    return _identity(app_url) == _identity(direct_url)


def migration_url(settings: Settings) -> str:
    """URL for Alembic: the direct (non-pooled) URL if set, else the app URL.

    Refuses a direct URL that names another database than the app URL: overriding only
    DATABASE_URL (e.g. to SQLite for a local run) must never migrate the database in
    DATABASE_URL_DIRECT while the app writes elsewhere.
    """
    direct = settings.database_url_direct
    if direct is None:
        return settings.database_url
    if not same_database(settings.database_url, direct):
        raise DatabaseMismatchError(
            "DATABASE_URL_DIRECT does not point at the same database as DATABASE_URL "
            "(driver, user, host without '-pooler', database name); set both, or leave "
            "DATABASE_URL_DIRECT empty"
        )
    return direct


__all__ = [
    "PG_DRIVER",
    "DatabaseMismatchError",
    "same_database",
    "is_postgres",
    "migration_url",
    "normalize_database_url",
]
