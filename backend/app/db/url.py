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


def migration_url(settings: Settings) -> str:
    """URL for Alembic: the direct (non-pooled) URL if set, else the app URL."""
    return settings.database_url_direct or settings.database_url


__all__ = ["PG_DRIVER", "is_postgres", "migration_url", "normalize_database_url"]
