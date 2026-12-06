"""Test-wide guards: tests run on SQLite and can never reach a real (e.g. Neon) database.

``Settings`` reads ``.env``, which may hold real PostgreSQL URLs. Environment variables take
precedence over ``.env``, so both database variables are overridden here, at import time,
before any test module builds a ``Settings``. As a second line of defence every psycopg
connection attempt raises.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DATABASE_URL_DIRECT"] = ""  # empty = not set (see Settings)


class RealDatabaseBlocked(RuntimeError):
    pass


def _blocked(*_: Any, **__: Any) -> Any:
    raise RealDatabaseBlocked("tests must not connect to PostgreSQL; use SQLite")


@pytest.fixture(autouse=True, scope="session")
def _block_postgres() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as mp:
        try:
            import psycopg
        except ImportError:  # pragma: no cover - driver not installed
            yield
            return
        mp.setattr(psycopg, "connect", _blocked)
        mp.setattr(psycopg.Connection, "connect", classmethod(_blocked))
        yield
