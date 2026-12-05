"""Module B pipelines, repeated-CV tuning on TRAIN and the pre-registered selection rule."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import ClassifierMixin
from sklearn.model_selection import RandomizedSearchCV, RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline

from modules.complication_intelligence.training.estimators import EarlyStoppedGBM
from shared.data_processing.pipelines import build_preprocessor

SCORERS = {"roc_auc": "roc_auc", "pr_auc": "average_precision", "brier": "neg_brier_score"}


def classifier(name: str, modelling: dict[str, Any]) -> ClassifierMixin:
    spec = modelling["models"][name]
    params = dict(spec.get("params") or {})
    params["random_state"] = int(modelling["seed"])
    if name == "logistic_regression":
        from sklearn.linear_model import LogisticRegression

        return LogisticRegression(**params)
    if name in {"lightgbm", "xgboost"}:
        return EarlyStoppedGBM(**params)
    raise ValueError(f"unknown candidate {name!r}")


def build_pipeline(name: str, data_cfg: dict[str, Any], modelling: dict[str, Any]) -> Pipeline:
    """``Pipeline([("prep", shared Phase 03 preprocessor), ("clf", classifier)])``."""
    scale = bool(modelling["models"][name].get("scale", False))
    return Pipeline(
        [("prep", build_preprocessor(data_cfg, scale=scale)), ("clf", classifier(name, modelling))]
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


def param_distributions(name: str, modelling: dict[str, Any]) -> dict[str, Any]:
    space = modelling["models"][name].get("search") or {}
    return {f"clf__{k}": _distribution(v) for k, v in space.items()}


def cv_splitter(modelling: dict[str, Any]) -> RepeatedStratifiedKFold:
    cv = modelling["cv"]
    return RepeatedStratifiedKFold(
        n_splits=int(cv["n_splits"]),
        n_repeats=int(cv["n_repeats"]),
        random_state=int(modelling["seed"]),
    )


@dataclass
class TuningResult:
    model: str
    best_params: dict[str, Any]
    cv: dict[str, dict[str, float]]
    cv_folds: dict[str, list[float]]
    search_seconds: float
    refit_seconds: float
    estimator: Pipeline
    cv_results: pd.DataFrame = field(repr=False)


def _clean(v: Any) -> Any:
    return v.item() if isinstance(v, np.generic) else v


def tune(
    name: str,
    data_cfg: dict[str, Any],
    modelling: dict[str, Any],
    X: pd.DataFrame,
    y: np.ndarray,
) -> TuningResult:
    """RandomizedSearchCV with repeated stratified k-fold on TRAIN; refit best on all TRAIN."""
    metric = modelling["primary_metric"]
    space = param_distributions(name, modelling)
    search = RandomizedSearchCV(
        build_pipeline(name, data_cfg, modelling),
        space,
        n_iter=int(modelling["search"]["n_iter"]) if space else 1,
        scoring=SCORERS,
        refit=metric,
        cv=cv_splitter(modelling),
        n_jobs=modelling["search"].get("n_jobs", -1),
        random_state=int(modelling["seed"]),
        error_score="raise",
    )
    start = time.perf_counter()
    search.fit(X, y)
    elapsed = time.perf_counter() - start
    i = int(search.best_index_)
    res = search.cv_results_
    k = int(modelling["cv"]["n_splits"]) * int(modelling["cv"]["n_repeats"])
    cv: dict[str, dict[str, float]] = {}
    folds: dict[str, list[float]] = {}
    for m in SCORERS:
        sign = -1.0 if m == "brier" else 1.0
        scores = [sign * float(res[f"split{j}_test_{m}"][i]) for j in range(k)]
        folds[m] = scores
        cv[m] = {"mean": float(np.mean(scores)), "std": float(np.std(scores, ddof=1))}
    keep = [c for c in res if c.startswith(("param_", "mean_test", "std_test", "rank_test"))]
    return TuningResult(
        model=name,
        best_params={kk.removeprefix("clf__"): _clean(v) for kk, v in search.best_params_.items()},
        cv=cv,
        cv_folds=folds,
        search_seconds=elapsed,
        refit_seconds=float(search.refit_time_),
        estimator=search.best_estimator_,
        cv_results=pd.DataFrame({c: res[c] for c in keep}),
    )


def select_model(results: dict[str, Any], modelling: dict[str, Any]) -> tuple[str, str]:
    """Pre-registered rule: tied = within ``within_sd`` CV SDs (of the best) of the best
    CV mean primary metric; the simplest tied candidate wins."""
    metric = modelling["primary_metric"]
    rule = modelling["tie_rule"]
    means = {n: r.cv[metric]["mean"] for n, r in results.items()}
    best = max(means, key=lambda n: means[n])
    margin = float(rule["within_sd"]) * results[best].cv[metric]["std"]
    tied = [n for n in means if means[best] - means[n] <= margin]
    order = list(rule["simplicity_order"])
    chosen = min(tied, key=lambda n: order.index(n) if n in order else len(order))
    detail = ", ".join(f"{n} {means[n]:.4f}" for n in sorted(means, key=lambda n: -means[n]))
    reason = (
        f"pre-registered rule: best CV mean {metric} {best} {means[best]:.4f}; tied (within "
        f"{rule['within_sd']} SD = {margin:.4f}): {', '.join(tied)}; simplest tied = {chosen} "
        f"[{detail}]"
    )
    return chosen, reason


__all__ = [
    "SCORERS",
    "TuningResult",
    "build_pipeline",
    "classifier",
    "cv_splitter",
    "param_distributions",
    "select_model",
    "tune",
]
