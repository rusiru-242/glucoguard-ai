"""Tiny synthetic fixture models for the API, predictor and UI-contract tests.

They are trained with the real pipeline code (``train_all`` / ``train_classifiers`` /
``train_survival`` and ``build_background``) on the synthetic projects of the module test
helpers, so every model type, metadata field and explanation path is the production one. Their
numbers mean nothing: they exist so the tests run on a fresh clone without the real models.

The committed copy lives in ``tests/fixtures/models/<A|B|C>/models/...`` (rebuilt with
``python scripts/build_test_fixtures.py``). Only the ``models/`` trees are committed: each
explainer's background parquet cache is included, so the synthetic TRAIN split is not needed.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from backend.app.services.registry import ModulePaths
from modules.complication_intelligence.prediction.predictor import MODEL_DIRS, RESEARCH_MODELS

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "models"
BACKGROUND_ROWS = 200
MODELS_SUBDIR = {"A": "models/module_a", "B": "models/module_b", "C": "models/module_c"}
# evaluation-only variants the API never loads
UNUSED_B = ("kidney_reduced_no_bp", "cardiovascular_no_bp")


def train_a(root: Path) -> Path:
    from modules.early_detection.training.train import train_all
    from shared.explainability.background import build_background
    from tests.module_a.conftest import make_project, small_training_config

    make_project(root)
    cfg = small_training_config()
    train_all(cfg, root)
    models = root / cfg["output"]["models_dir"]
    for label in ("elevated_risk", "undiagnosed_diabetes"):
        build_background(models / label, root, max_rows=BACKGROUND_ROWS, seed=42)
    return models


def train_b(root: Path) -> Path:
    from modules.complication_intelligence.cardiovascular.survival.train import train_survival
    from modules.complication_intelligence.training.train import train_classifiers
    from shared.explainability.background import build_background
    from tests.module_b.conftest import make_project, small_config

    make_project(root)
    cfg = small_config()
    train_classifiers(cfg, root)
    train_survival(cfg, root)
    models = root / cfg["modelling"]["output"]["models_dir"]
    for d in {*MODEL_DIRS.values(), *RESEARCH_MODELS.values()}:
        build_background(models / d, root, max_rows=BACKGROUND_ROWS, seed=42)
    return models


def train_c(root: Path) -> Path:
    from modules.hospital_outcome.training.train import train_all
    from shared.explainability.background import build_background
    from tests.module_c.conftest import make_project, small_config

    make_project(root)
    cfg = small_config()
    train_all(cfg, root)
    models = root / cfg["output"]["models_dir"]
    build_background(models / "readmit_30d", root, max_rows=BACKGROUND_ROWS, seed=42)
    return models


TRAINERS: dict[str, Callable[[Path], Path]] = {"A": train_a, "B": train_b, "C": train_c}


def build(dest: Path = FIXTURE_ROOT, work: Path | None = None) -> None:
    """Train the synthetic projects in ``work``; copy their ``models/`` trees to ``dest``."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        base = work or Path(tmp)
        if dest.exists():
            shutil.rmtree(dest)
        for code, train in TRAINERS.items():
            root = base / code
            root.mkdir(parents=True, exist_ok=True)
            models = train(root)
            out = dest / code / MODELS_SUBDIR[code]
            shutil.copytree(models, out)
            if code == "B":
                for d in UNUSED_B:
                    shutil.rmtree(out / d, ignore_errors=True)


def fixture_paths(root: Path = FIXTURE_ROOT) -> dict[str, ModulePaths]:
    """``ModulePaths`` for the committed fixture models (each module has its own project root)."""
    return {
        code: ModulePaths(root / code / MODELS_SUBDIR[code], root / code) for code in MODELS_SUBDIR
    }
