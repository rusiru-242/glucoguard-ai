"""Module A estimators: the shared Phase 03 preprocessor + one classifier in a single Pipeline.

Because preprocessing (imputation, missing indicators, scaling, one-hot encoding) lives inside
the Pipeline, cross-validation and tuning refit it on each training fold only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from scipy import stats
from sklearn.base import ClassifierMixin
from sklearn.pipeline import Pipeline

from shared.data_processing.pipelines import build_preprocessor


def _logistic_regression(params: dict[str, Any]) -> ClassifierMixin:
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(**params)


def _random_forest(params: dict[str, Any]) -> ClassifierMixin:
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(**params)


def _xgboost(params: dict[str, Any]) -> ClassifierMixin:
    from xgboost import XGBClassifier

    return XGBClassifier(**params)


def _lightgbm(params: dict[str, Any]) -> ClassifierMixin:
    from lightgbm import LGBMClassifier

    return LGBMClassifier(**params)


BUILDERS: dict[str, Callable[[dict[str, Any]], ClassifierMixin]] = {
    "logistic_regression": _logistic_regression,
    "random_forest": _random_forest,
    "xgboost": _xgboost,
    "lightgbm": _lightgbm,
}


def model_names(train_cfg: dict[str, Any]) -> list[str]:
    names = list(train_cfg["models"])
    unknown = [n for n in names if n not in BUILDERS]
    if unknown:
        raise ValueError(f"unknown model(s) in config: {unknown}; known: {list(BUILDERS)}")
    return names


def pos_weight(y: np.ndarray) -> float:
    """negatives / positives, for scale_pos_weight."""
    pos = int(np.sum(y == 1))
    if pos == 0:
        raise ValueError("no positive labels in the training data")
    return float(np.sum(y == 0)) / pos


def classifier(name: str, train_cfg: dict[str, Any], y: np.ndarray) -> ClassifierMixin:
    spec = train_cfg["models"][name]
    params = dict(spec.get("params") or {})
    params["random_state"] = int(train_cfg["seed"])
    if spec.get("scale_pos_weight") == "from_training_labels":
        params["scale_pos_weight"] = pos_weight(y)
    return BUILDERS[name](params)


def build_pipeline(
    name: str, data_cfg: dict[str, Any], train_cfg: dict[str, Any], y: np.ndarray
) -> Pipeline:
    """Unfitted ``Pipeline([("prep", preprocessor), ("clf", classifier)])``."""
    scale = bool(train_cfg["models"][name].get("scale", False))
    return Pipeline(
        [
            ("prep", build_preprocessor(data_cfg, scale=scale)),
            ("clf", classifier(name, train_cfg, y)),
        ]
    )


def _distribution(spec: Any) -> Any:
    if isinstance(spec, list):
        return spec
    if isinstance(spec, dict) and len(spec) == 1:
        kind, (low, high) = next(iter(spec.items()))
        if kind == "loguniform":
            return stats.loguniform(float(low), float(high))
        if kind == "uniform":
            return stats.uniform(float(low), float(high) - float(low))
        if kind == "randint":
            return stats.randint(int(low), int(high))
    raise ValueError(f"unsupported search distribution: {spec!r}")


def param_distributions(name: str, train_cfg: dict[str, Any]) -> dict[str, Any]:
    """Search space for RandomizedSearchCV, with keys prefixed for the ``clf`` step."""
    space = train_cfg["models"][name].get("search") or {}
    return {f"clf__{k}": _distribution(v) for k, v in space.items()}


__all__ = [
    "BUILDERS",
    "build_pipeline",
    "classifier",
    "model_names",
    "param_distributions",
    "pos_weight",
]
