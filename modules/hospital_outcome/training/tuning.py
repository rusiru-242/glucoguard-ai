"""Module C pipelines, patient-grouped CV tuning on TRAIN, and the pre-registered 1-SE rule.

Groups (``patient_nbr``) reach the CV splitter and the boosted models' inner early-stopping
split through scikit-learn metadata routing; they are never a model input.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn import config_context
from sklearn.base import ClassifierMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RandomizedSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from modules.hospital_outcome.training.estimators import GroupedEarlyStoppedGBM
from modules.hospital_outcome.training.features import build_model_preprocessor

SCORERS = {"roc_auc": "roc_auc", "pr_auc": "average_precision", "brier": "neg_brier_score"}


def classifier(name: str, train_cfg: dict[str, Any]) -> ClassifierMixin:
    params = dict(train_cfg["models"][name].get("params") or {})
    params["random_state"] = int(train_cfg["seed"])
    if name == "logistic_regression":
        return LogisticRegression(**params)
    if name == "random_forest":
        return RandomForestClassifier(**params)
    if name in {"lightgbm", "xgboost", "catboost"}:
        return GroupedEarlyStoppedGBM(**params).set_fit_request(groups=True)
    raise ValueError(f"unknown candidate {name!r}")


def build_pipeline(name: str, spec_cfg: dict[str, Any], train_cfg: dict[str, Any]) -> Pipeline:
    """Must be called inside ``routing()`` (boosted models request ``groups``)."""
    kind = train_cfg["models"][name]["preprocessing"]
    return Pipeline(
        [("prep", build_model_preprocessor(kind, spec_cfg)), ("clf", classifier(name, train_cfg))]
    )


def routing() -> Any:
    """Context in which ``groups`` are routed to splitters and to estimators that request them."""
    return config_context(enable_metadata_routing=True)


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
    space = train_cfg["models"][name].get("search") or {}
    return {f"clf__{k}": _distribution(v) for k, v in space.items()}


def cv_splitter(train_cfg: dict[str, Any]) -> StratifiedGroupKFold:
    cv = train_cfg["cv"]
    if cv["method"] != "stratified_group_kfold":
        raise ValueError(f"unsupported CV method {cv['method']!r}")
    return StratifiedGroupKFold(
        n_splits=int(cv["n_splits"]),
        shuffle=bool(cv.get("shuffle", True)),
        random_state=int(train_cfg["seed"]),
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
    spec_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
) -> TuningResult:
    """RandomizedSearchCV with patient-grouped folds on TRAIN; refit best on all of TRAIN."""
    metric = train_cfg["primary_metric"]
    k = int(train_cfg["cv"]["n_splits"])
    with routing():
        space = param_distributions(name, train_cfg)
        search = RandomizedSearchCV(
            build_pipeline(name, spec_cfg, train_cfg),
            space,
            n_iter=int(train_cfg["search"]["n_iter"]) if space else 1,
            scoring=SCORERS,
            refit=metric,
            cv=cv_splitter(train_cfg),
            n_jobs=train_cfg["search"].get("n_jobs", -1),
            random_state=int(train_cfg["seed"]),
            error_score="raise",
        )
        start = time.perf_counter()
        search.fit(X, y, groups=groups)
        elapsed = time.perf_counter() - start
    i = int(search.best_index_)
    res = search.cv_results_
    cv: dict[str, dict[str, float]] = {}
    folds: dict[str, list[float]] = {}
    for m in SCORERS:
        sign = -1.0 if m == "brier" else 1.0
        scores = [sign * float(res[f"split{j}_test_{m}"][i]) for j in range(k)]
        folds[m] = scores
        sd = float(np.std(scores, ddof=1))
        cv[m] = {"mean": float(np.mean(scores)), "std": sd, "se": sd / math.sqrt(k)}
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


def select_model(results: dict[str, Any], train_cfg: dict[str, Any]) -> tuple[str, str]:
    """Pre-registered rule: tied = within ``within_se`` standard errors (SD of the best
    candidate's fold scores / sqrt(n_folds)) of the best CV mean; the simplest tied wins."""
    metric = train_cfg["primary_metric"]
    rule = train_cfg["tie_rule"]
    k = int(train_cfg["cv"]["n_splits"])
    means = {n: r.cv[metric]["mean"] for n, r in results.items()}
    best = max(means, key=lambda n: means[n])
    se = results[best].cv[metric]["std"] / math.sqrt(k)
    margin = float(rule["within_se"]) * se
    tied = [n for n in means if means[best] - means[n] <= margin]
    order = list(rule["simplicity_order"])
    chosen = min(tied, key=lambda n: order.index(n) if n in order else len(order))
    detail = ", ".join(f"{n} {means[n]:.4f}" for n in sorted(means, key=lambda n: -means[n]))
    reason = (
        f"pre-registered rule: best CV mean {metric} {best} {means[best]:.4f}; tied (within "
        f"{rule['within_se']} SE = {margin:.4f}): {', '.join(tied)}; simplest tied = {chosen} "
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
    "routing",
    "select_model",
    "tune",
]
