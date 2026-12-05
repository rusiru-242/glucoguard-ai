"""Hyperparameter tuning on TRAIN only: stratified k-fold RandomizedSearchCV.

The estimator passed to the search is the full Pipeline (preprocessor + classifier), so every
candidate refits imputation / encoding / scaling inside each training fold.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline

from modules.early_detection.training.models import build_pipeline, param_distributions

# Name used in reports/config -> sklearn scorer.
SCORERS = {"roc_auc": "roc_auc", "pr_auc": "average_precision", "brier": "neg_brier_score"}


@dataclass
class TuningResult:
    model: str
    primary_metric: str
    best_params: dict[str, Any]
    cv: dict[str, dict[str, float]]  # metric -> {"mean", "std"} for the best candidate
    cv_folds: dict[str, list[float]]  # metric -> per-fold scores for the best candidate
    search_seconds: float
    refit_seconds: float
    estimator: Pipeline  # best candidate refitted on all of TRAIN
    cv_results: pd.DataFrame = field(repr=False)


def cv_splitter(train_cfg: dict[str, Any]) -> StratifiedKFold:
    return StratifiedKFold(
        n_splits=int(train_cfg["cv"]["n_splits"]), shuffle=True, random_state=int(train_cfg["seed"])
    )


def _clean(v: Any) -> Any:
    if isinstance(v, np.generic):
        return v.item()
    return v


def tune(
    name: str,
    data_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    X: pd.DataFrame,
    y: np.ndarray,
    primary_metric: str,
) -> TuningResult:
    """Tune one model on TRAIN; refit the best candidate on all of TRAIN."""
    pipe = build_pipeline(name, data_cfg, train_cfg, y)
    space = param_distributions(name, train_cfg)
    search = RandomizedSearchCV(
        pipe,
        space,
        n_iter=int(train_cfg["search"]["n_iter"]) if space else 1,
        scoring=SCORERS,
        refit=primary_metric,
        cv=cv_splitter(train_cfg),
        n_jobs=train_cfg["search"].get("n_jobs", -1),
        random_state=int(train_cfg["seed"]),
        return_train_score=False,
        error_score="raise",
    )
    start = time.perf_counter()
    search.fit(X, y)
    elapsed = time.perf_counter() - start

    i = int(search.best_index_)
    res = search.cv_results_
    n_splits = int(train_cfg["cv"]["n_splits"])
    cv: dict[str, dict[str, float]] = {}
    folds: dict[str, list[float]] = {}
    for metric in SCORERS:
        sign = -1.0 if metric == "brier" else 1.0
        scores = [sign * float(res[f"split{k}_test_{metric}"][i]) for k in range(n_splits)]
        folds[metric] = scores
        cv[metric] = {"mean": float(np.mean(scores)), "std": float(np.std(scores, ddof=1))}

    params = {k.removeprefix("clf__"): _clean(v) for k, v in search.best_params_.items()}
    table = pd.DataFrame(res).drop(columns=["params"], errors="ignore")
    return TuningResult(
        model=name,
        primary_metric=primary_metric,
        best_params=params,
        cv=cv,
        cv_folds=folds,
        search_seconds=elapsed,
        refit_seconds=float(search.refit_time_),
        estimator=search.best_estimator_,
        cv_results=table,
    )


def select_model(
    results: dict[str, TuningResult], primary_metric: str, train_cfg: dict[str, Any]
) -> tuple[str, str]:
    """Best CV mean of the primary metric; ties within tolerance go to the simplest model."""
    sel = train_cfg["selection"]
    tol = float(sel["tie_tolerance"])
    means = {n: r.cv[primary_metric]["mean"] for n, r in results.items()}
    best = max(means, key=lambda n: means[n])
    tied = [n for n in means if means[best] - means[n] <= tol]
    order = list(sel["simplicity_order"])
    chosen = min(tied, key=lambda n: order.index(n) if n in order else len(order))
    if chosen == best:
        reason = f"highest CV mean {primary_metric} on TRAIN ({means[best]:.4f})" + (
            f"; tied within {tol} with {', '.join(t for t in tied if t != best)}"
            if len(tied) > 1
            else ""
        )
    else:
        reason = (
            f"within {tol} of the best CV mean {primary_metric} ({best}: {means[best]:.4f} vs "
            f"{means[chosen]:.4f}) and simpler by the configured order"
        )
    return chosen, reason


__all__ = ["SCORERS", "TuningResult", "cv_splitter", "select_model", "tune"]
