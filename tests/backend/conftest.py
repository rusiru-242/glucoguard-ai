"""Backend API fixtures: small synthetic A, B and C models (trained once per session) served by
a TestClient app on a SQLite file database, with the job runner in thread mode.

The synthetic projects come from the module test helpers; reports (evaluation dashboard, global
SHAP) are the committed files under reports/.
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
from modules.complication_intelligence.prediction.predictor import MODEL_DIRS, RESEARCH_MODELS
from shared.explainability.background import build_background
from shared.utilities.paths import get_project_root

ROOT = get_project_root()


def _train_a(root: Path) -> Path:
    from modules.early_detection.training.train import train_all
    from tests.module_a.conftest import make_project, small_training_config

    make_project(root)
    cfg = small_training_config()
    train_all(cfg, root)
    models = root / cfg["output"]["models_dir"]
    for label in ("elevated_risk", "undiagnosed_diabetes"):
        build_background(models / label, root, max_rows=200, seed=42)
    return models


def _train_b(root: Path) -> Path:
    from modules.complication_intelligence.cardiovascular.survival.train import train_survival
    from modules.complication_intelligence.training.train import train_classifiers
    from tests.module_b.conftest import make_project, small_config

    make_project(root)
    cfg = small_config()
    train_classifiers(cfg, root)
    train_survival(cfg, root)
    models = root / cfg["modelling"]["output"]["models_dir"]
    for d in {*MODEL_DIRS.values(), *RESEARCH_MODELS.values()}:
        build_background(models / d, root, max_rows=200, seed=42)
    return models


def _train_c(root: Path) -> Path:
    from modules.hospital_outcome.training.train import train_all
    from tests.module_c.conftest import make_project, small_config

    make_project(root)
    cfg = small_config()
    train_all(cfg, root)
    models = root / cfg["output"]["models_dir"]
    build_background(models / "readmit_30d", root, max_rows=200, seed=42)
    return models


@pytest.fixture(scope="session")
def module_paths(tmp_path_factory: pytest.TempPathFactory) -> dict[str, ModulePaths]:
    base = tmp_path_factory.mktemp("api_models")
    out = {}
    for code, train in (("A", _train_a), ("B", _train_b), ("C", _train_c)):
        root = base / code
        root.mkdir()
        out[code] = ModulePaths(train(root), root)
    return out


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
        "cors_origins": "http://localhost:5173",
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
