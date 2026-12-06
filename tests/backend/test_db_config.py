"""Database URL handling, pool settings and the no-real-database test guard.

All URLs here are fake (``.invalid`` hosts); no test opens a PostgreSQL connection.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.pool import NullPool, QueuePool

from backend.app import main
from backend.app.config import Settings
from backend.app.db.session import make_engine, upgrade
from backend.app.db.url import (
    DatabaseMismatchError,
    is_postgres,
    migration_url,
    normalize_database_url,
    same_database,
)
from backend.app.services.registry import ModulePaths
from tests.backend.conftest import make_client
from tests.backend.helpers import API

FAKE = "postgresql://user:s3cr%40t@ep-fake-pooler.example.invalid/neondb?sslmode=require&channel_binding=require"
FAKE_DIRECT = "postgres://user:s3cr%40t@ep-fake.example.invalid/neondb?sslmode=require"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (FAKE, "postgresql+psycopg" + FAKE[len("postgresql") :]),
        (FAKE_DIRECT, "postgresql+psycopg" + FAKE_DIRECT[len("postgres") :]),
        ("postgresql+psycopg://u@h/db", "postgresql+psycopg://u@h/db"),
        ("sqlite:///./x.db", "sqlite:///./x.db"),
        ("sqlite://", "sqlite://"),
    ],
)
def test_normalize_keeps_everything_but_the_scheme(url: str, expected: str) -> None:
    assert normalize_database_url(url) == expected
    assert normalize_database_url(expected) == expected  # idempotent


def test_settings_normalize_both_urls() -> None:
    s = Settings(database_url=FAKE, database_url_direct=FAKE_DIRECT)
    assert s.database_url.startswith("postgresql+psycopg://")
    assert s.database_url.endswith("?sslmode=require&channel_binding=require")
    assert s.database_url_direct is not None
    assert s.database_url_direct.startswith("postgresql+psycopg://")


def test_empty_direct_url_means_unset_and_migrations_fall_back() -> None:
    s = Settings(database_url=FAKE, database_url_direct="")
    assert s.database_url_direct is None
    assert migration_url(s) == s.database_url


def test_migrations_prefer_direct_url() -> None:
    s = Settings(database_url=FAKE, database_url_direct=FAKE_DIRECT)
    assert migration_url(s) == s.database_url_direct


def test_empty_database_url_is_rejected() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL is empty"):
        Settings(database_url="  ")


def test_tests_never_see_real_database_urls() -> None:
    s = Settings()  # reads env + .env, as the app does
    assert s.database_url.startswith("sqlite")
    assert s.database_url_direct is None
    assert not is_postgres(migration_url(s))


def test_postgres_engine_uses_psycopg3_small_pool_and_pre_ping() -> None:
    engine = make_engine(FAKE, pool_size=2, max_overflow=3, pool_recycle=300)
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.query["sslmode"] == "require"
        assert engine.url.query["channel_binding"] == "require"
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.size() == 2
        assert engine.pool._max_overflow == 3
        assert engine.pool._recycle == 300
        assert engine.pool._pre_ping is True
        assert engine.hide_parameters is True
        assert "s3cr" not in repr(engine)  # password masked
    finally:
        engine.dispose()


class _Intercepted(Exception):
    pass


def _connect_kwargs(url: str) -> dict[str, Any]:
    """Keyword arguments the engine would pass to psycopg.connect.

    Captured with SQLAlchemy's ``do_connect`` event, which fires before the driver is
    called, so the test touches no psycopg global (the session-wide PostgreSQL guard in
    tests/conftest.py is left alone) and no connection is ever attempted.
    """
    seen: dict[str, Any] = {}
    engine = make_engine(url, null_pool=True)

    @event.listens_for(engine, "do_connect")
    def _capture(dialect: Any, conn_rec: Any, cargs: Any, cparams: dict[str, Any]) -> None:
        seen.update(cparams)
        raise _Intercepted

    try:
        with pytest.raises(_Intercepted):
            engine.connect()
    finally:
        engine.dispose()
    return seen


def test_pooled_host_disables_prepared_statements_direct_does_not() -> None:
    pooled = _connect_kwargs(FAKE)
    assert "prepare_threshold" in pooled and pooled["prepare_threshold"] is None
    assert pooled["sslmode"] == "require" and pooled["channel_binding"] == "require"
    direct = _connect_kwargs(FAKE_DIRECT)
    assert "prepare_threshold" not in direct


def test_null_pool_for_one_off_work() -> None:
    engine = make_engine(FAKE, null_pool=True)
    try:
        assert isinstance(engine.pool, NullPool)
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()


def test_postgres_connections_are_blocked_in_tests() -> None:
    engine = make_engine(FAKE, null_pool=True)
    try:
        with pytest.raises(Exception, match="tests must not connect to PostgreSQL"):
            engine.connect()
    finally:
        engine.dispose()


def _migrated_sqlite(tmp_path: Path) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"  # same file make_settings uses
    engine = make_engine(url)
    upgrade(engine)
    engine.dispose()
    return url


def _spy_migrations(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(main, "upgrade", lambda engine: calls.append("app-url"))
    monkeypatch.setattr(main, "upgrade_url", lambda url: calls.append(f"direct:{url}"))
    return calls


def test_auto_migrate_false_runs_no_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module_paths: dict[str, ModulePaths]
) -> None:
    _migrated_sqlite(tmp_path)
    calls = _spy_migrations(monkeypatch)
    with make_client(tmp_path, module_paths, auto_migrate=False) as c:
        assert c.get(f"{API}/health").status_code == 200
    assert calls == []


def test_auto_migrate_uses_direct_url_when_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module_paths: dict[str, ModulePaths]
) -> None:
    direct = _migrated_sqlite(tmp_path)  # stands in for the direct URL
    calls = _spy_migrations(monkeypatch)
    with make_client(tmp_path, module_paths, auto_migrate=True, database_url_direct=direct):
        pass
    assert calls == [f"direct:{direct}"]


def test_direct_url_for_another_database_is_refused() -> None:
    """Overriding only DATABASE_URL (e.g. SQLite) must not migrate the .env direct database."""
    s = Settings(database_url="sqlite:///./local.db", database_url_direct=FAKE_DIRECT)
    with pytest.raises(DatabaseMismatchError) as exc:
        migration_url(s)
    assert "s3cr" not in str(exc.value) and "invalid" not in str(exc.value)  # no URL parts
    other_db = FAKE_DIRECT.replace("/neondb", "/otherdb")
    with pytest.raises(DatabaseMismatchError):
        migration_url(Settings(database_url=FAKE, database_url_direct=other_db))


def test_neon_pooled_and_direct_hosts_are_the_same_database() -> None:
    assert same_database(FAKE, FAKE_DIRECT)
    assert same_database("sqlite:///./a.db", "sqlite:///./a.db")
    assert not same_database("sqlite:///./a.db", "sqlite:///./b.db")


def test_startup_refuses_mismatched_direct_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module_paths: dict[str, ModulePaths]
) -> None:
    calls = _spy_migrations(monkeypatch)
    with (
        pytest.raises(DatabaseMismatchError),
        make_client(tmp_path, module_paths, auto_migrate=True, database_url_direct=FAKE_DIRECT),
    ):
        pass
    assert calls == []
