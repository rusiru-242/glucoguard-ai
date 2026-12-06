"""Backend API fixtures: the committed synthetic A, B and C fixture models
(tests/fixtures/models, built by scripts/build_test_fixtures.py with the real pipeline code)
served by a TestClient app on a SQLite file database, with the job runner in thread mode.

Reports (evaluation dashboard, global SHAP) are the committed files under reports/.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services.registry import ModelRegistry, ModulePaths
from shared.utilities.paths import get_project_root
from tests.fixture_models import fixture_paths

ROOT = get_project_root()


@pytest.fixture(scope="session")
def module_paths() -> dict[str, ModulePaths]:
    """The committed synthetic fixture models (tests/fixture_models.py); read-only."""
    return fixture_paths()


@pytest.fixture(scope="session")
def registry(module_paths: dict[str, ModulePaths]) -> ModelRegistry:
    reg = ModelRegistry.load(ROOT, module_paths)
    reg.warm()
    return reg


def make_settings(tmp: Path, **overrides: Any) -> Settings:
    tmp.mkdir(parents=True, exist_ok=True)
    values: dict[str, Any] = {
        "database_url": f"sqlite:///{(tmp / 'api.db').as_posix()}",
        "log_level": "INFO",
        "job_executor": "thread",
        "job_workers": 1,
        "jobs_dir": tmp / "jobs",
        "batch_chunk_rows": 2,
        "project_root": ROOT,
        "api_key": None,
        "cors_origins": "http://localhost:5180",
        "rate_limit_enabled": False,  # tests/backend/test_security.py enables it
    }
    values.update(overrides)
    return Settings(**values)


def make_client(
    tmp: Path,
    module_paths: dict[str, ModulePaths],
    registry: ModelRegistry | None = None,
    **overrides: Any,
) -> TestClient:
    app = create_app(make_settings(tmp, **overrides), registry=registry, module_paths=module_paths)
    return TestClient(app)


@pytest.fixture
def client(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> Iterator[TestClient]:
    with make_client(tmp_path, module_paths, registry) as c:
        yield c
