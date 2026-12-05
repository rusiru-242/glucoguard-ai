"""Module B cardiovascular classifier: train (TRAIN + VALIDATION only) and load the saved model.

Shared logic lives in modules/complication_intelligence/training; the features, candidates and
pre-registered rules are in configs/module_b.yaml (modelling.classifiers.cardiovascular).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.complication_intelligence.prediction.predictor import LoadedModel, load_model
from modules.complication_intelligence.training.train import ClassifierResult, train_classifiers

NAME = "cardiovascular"


def train(cfg: dict[str, Any], root: Path) -> ClassifierResult:
    return train_classifiers(cfg, root, [NAME])[0]


def load(models_dir: Path, verify_hash: bool = True) -> LoadedModel:
    return load_model(Path(models_dir) / NAME, verify_hash)


__all__ = ["NAME", "load", "train"]
