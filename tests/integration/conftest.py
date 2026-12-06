"""End-to-end fixtures: the REAL models served by the API on a throw-away SQLite database.

Every test here needs the git-ignored trained models (``requires_models``); the golden and
batch tests also need the processed splits (``requires_data``). On a fresh clone they skip.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.services.registry import ModelRegistry
from tests.backend.conftest import make_settings
from tests.conftest import real_models_available

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def real_registry() -> ModelRegistry:
    if not real_models_available():
        pytest.skip("real models not available")
    reg = ModelRegistry.load(ROOT)
    reg.warm()
    return reg


@pytest.fixture(scope="module")
def real_client(
    tmp_path_factory: pytest.TempPathFactory, real_registry: ModelRegistry
) -> Iterator[TestClient]:
    tmp = tmp_path_factory.mktemp("integration")
    settings = make_settings(tmp, batch_chunk_rows=1000, max_batch_rows=50_000)
    with TestClient(create_app(settings, registry=real_registry)) as c:
        yield c
