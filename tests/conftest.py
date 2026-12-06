"""Test-wide guards and test tiers.

Tiers: tests marked ``requires_models`` / ``requires_data`` need the real (git-ignored) models or
processed datasets. They are skipped with a clear reason when those are missing, so a fresh
clone runs ``pytest`` (or ``pytest -m "not requires_models and not requires_data"``, as in CI)
without them. Everything else uses synthetic data or the committed fixture models
(tests/fixture_models.py).

Database: tests run on SQLite and can never reach a real (e.g. Neon) database.

``Settings`` reads ``.env``, which may hold real PostgreSQL URLs. Environment variables take
precedence over ``.env``, so both database variables are overridden here, at import time,
before any test module builds a ``Settings``. As a second line of defence every psycopg
connection attempt raises.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DATABASE_URL_DIRECT"] = ""  # empty = not set (see Settings)


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def real_models_available() -> bool:
    """Every served model binary is present (the registry would load)."""
    models = _root() / "models"
    return all(
        (models / d / "model.joblib").exists()
        for d in (
            "module_a/elevated_risk",
            "module_a/undiagnosed_diabetes",
            "module_b/kidney_reduced",
            "module_b/kidney",
            "module_b/cardiovascular",
            "module_b/eye",
            "module_b/neuropathy",
            "module_b/cardiovascular_survival",
            "module_c/readmit_30d",
        )
    )


def real_data_available() -> bool:
    """The processed TRAIN/VALIDATION splits of all three modules are present."""
    d = _root() / "datasets"
    return all(
        (d / p).exists()
        for p in (
            "early_detection/processed/train.parquet",
            "early_detection/processed/val.parquet",
            "complications/processed/kidney/val.parquet",
            "readmission/processed/val.parquet",
        )
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    have_models, have_data = real_models_available(), real_data_available()
    skip_models = pytest.mark.skip(reason="requires_models: real models/ binaries not present")
    skip_data = pytest.mark.skip(reason="requires_data: processed datasets not present")
    for item in items:
        if "requires_models" in item.keywords and not have_models:
            item.add_marker(skip_models)
        if "requires_data" in item.keywords and not have_data:
            item.add_marker(skip_data)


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
