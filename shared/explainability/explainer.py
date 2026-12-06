"""SHAP explanations of the BASE model (before calibration), per original feature.

``explain(bundle, X)`` picks the explainer from the fitted classifier:

- logistic regression -> ``shap.LinearExplainer`` (interventional, background mean);
- random forest / LightGBM / XGBoost -> ``shap.TreeExplainer`` (interventional, background);
- CatBoost -> ``shap.TreeExplainer`` with tree-path-dependent perturbation (CatBoost does not
  support an interventional background in SHAP).

What is explained:

- LR and boosted trees: the base model's log-odds (``decision_function`` / raw margin).
- Random forest: the base model's probability (mean of the trees' leaf probabilities). A forest's
  log-odds is not a sum over trees, so SHAP cannot split it exactly; the probability is the
  forest's own additive output.

Calibration (sigmoid or isotonic) is a monotonic, non-decreasing map applied after the base
model, so it keeps the ranking of patients; feature rankings and the direction of each
contribution describe the calibrated estimate too, but SHAP values are not in calibrated
probability units. Each explanation reports both the explained output and the calibrated
probability.

Every call checks additivity: base value + sum(SHAP) == explained output (tolerance 1e-4).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import shap
from joblib import Parallel, delayed
from scipy import sparse
from sklearn.base import BaseEstimator
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from shared.explainability.feature_map import aggregation_matrix, column_owners

TOLERANCE = 1e-4
#: Environment variable that sets the number of explanation worker processes (the Docker image
#: sets 1: each worker holds its own copy of the model, about 240 MB for the Module C forest,
#: and os.cpu_count() in a container reports the host's CPUs, not the container's limit).
EXPLAIN_WORKERS_ENV = "EXPLAIN_WORKERS"


def default_n_jobs(env: str | None = None, cpus: int | None = None) -> int:
    """EXPLAIN_WORKERS if set (>= 1), else min(8, CPUs - 1)."""
    env = os.environ.get(EXPLAIN_WORKERS_ENV) if env is None else env
    if env is not None and env.strip():
        n = int(env)
        if n < 1:
            raise ValueError(f"{EXPLAIN_WORKERS_ENV} must be >= 1, got {n}")
        return n
    return min(8, max(1, (cpus or os.cpu_count() or 2) - 1))


#: Tree SHAP with a background is about 0.1 s per row for the Module C forest; batches of at
#: least PARALLEL_MIN_ROWS rows are split over worker processes (identical results).
DEFAULT_N_JOBS = default_n_jobs()
PARALLEL_MIN_ROWS = 200
FORESTS = {"RandomForestClassifier", "ExtraTreesClassifier"}
BOOSTED = {"LGBMClassifier", "XGBClassifier", "CatBoostClassifier"}


class AdditivityError(RuntimeError):
    """base value + sum(SHAP) does not reproduce the model output."""


class UnsupportedModelError(TypeError):
    """No explainer is defined for this classifier."""


@dataclass
class Explanation:
    """SHAP values per original feature for ``n`` rows."""

    features: list[str]
    shap_values: np.ndarray  # (n, n_features)
    base_value: float
    output: np.ndarray  # explained output per row (log-odds or probability)
    output_space: str  # "log_odds" | "probability"
    probability: np.ndarray  # calibrated probability per row (the prediction shown)
    X: pd.DataFrame  # the model's input rows (raw features, before preprocessing)
    explainer: str
    meta: dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.shap_values)

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.shap_values, columns=self.features, index=self.X.index)


def _split_pipeline(model: Any) -> tuple[Pipeline, Any]:
    base = model.base if hasattr(model, "base") else model
    if not isinstance(base, Pipeline) or len(base.steps) < 2:
        raise UnsupportedModelError("expected a fitted Pipeline(preprocessor, classifier)")
    pre = base.steps[0][1] if len(base.steps) == 2 else Pipeline(base.steps[:-1])
    return pre, base.steps[-1][1]


def _dense(a: Any) -> np.ndarray:
    return np.asarray(a.toarray() if sparse.issparse(a) else a, dtype=float)


def raw_output(clf: BaseEstimator, Xt: np.ndarray) -> np.ndarray:
    """The output SHAP explains for this classifier (see module docstring)."""
    name = type(clf).__name__
    if isinstance(clf, LogisticRegression):
        return np.asarray(clf.decision_function(Xt), dtype=float)
    if name in FORESTS:
        return np.asarray(clf.predict_proba(Xt)[:, 1], dtype=float)
    if name == "LGBMClassifier":
        return np.asarray(clf.predict(Xt, raw_score=True), dtype=float)
    if name == "XGBClassifier":
        return np.asarray(clf.predict(Xt, output_margin=True), dtype=float)
    if name == "CatBoostClassifier":
        return np.asarray(clf.predict(Xt, prediction_type="RawFormulaVal"), dtype=float)
    raise UnsupportedModelError(f"no explainer for {name}")


def explainer_kind(clf: BaseEstimator) -> tuple[str, str]:
    """``(explainer name, output space)``."""
    name = type(clf).__name__
    if isinstance(clf, LogisticRegression):
        return "LinearExplainer", "log_odds"
    if name in FORESTS:
        return "TreeExplainer", "probability"
    if name in BOOSTED:
        return "TreeExplainer", "log_odds"
    raise UnsupportedModelError(f"no explainer for {name}")


def _class1(values: Any) -> np.ndarray:
    if isinstance(values, list):
        values = values[1] if len(values) == 2 else values[0]
    v = np.asarray(values, dtype=float)
    return v[:, :, 1] if v.ndim == 3 else v


def _scalar_base(expected: Any) -> float:
    e = np.atleast_1d(np.asarray(expected, dtype=float))
    return float(e[1] if e.size == 2 else e[0])


def _tree_values(explainer: Any, Xt: np.ndarray) -> np.ndarray:
    return _class1(explainer.shap_values(Xt, check_additivity=False))


class ModelExplainer:
    """SHAP explainer for one calibrated model, with a fixed background."""

    def __init__(
        self,
        model: Any,
        features: list[str],
        background: pd.DataFrame,
        tolerance: float = TOLERANCE,
        n_jobs: int = DEFAULT_N_JOBS,
    ) -> None:
        self.n_jobs = max(1, int(n_jobs))
        self.model = model
        self.features = list(features)
        self.tolerance = tolerance
        self.pre, self.clf = _split_pipeline(model)
        self.owners = column_owners(self.pre)
        self.agg = aggregation_matrix(self.owners, self.features)
        self.kind, self.output_space = explainer_kind(self.clf)
        bg = _dense(self.pre.transform(background[self.features]))
        self.background_rows = len(bg)
        name = type(self.clf).__name__
        if self.kind == "LinearExplainer":
            masker = shap.maskers.Independent(bg, max_samples=len(bg))
            self._shap: Any = shap.LinearExplainer(self.clf, masker)
        elif name == "CatBoostClassifier":
            self._shap = shap.TreeExplainer(self.clf, feature_perturbation="tree_path_dependent")
        else:
            self._shap = shap.TreeExplainer(
                self.clf, data=bg, feature_perturbation="interventional", model_output="raw"
            )
        self.base_value = _scalar_base(self._shap.expected_value)

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        return _dense(self.pre.transform(X[self.features]))

    def column_values(self, Xt: np.ndarray) -> np.ndarray:
        """SHAP values per preprocessor column (before aggregation)."""
        if self.kind == "LinearExplainer":
            return _class1(self._shap.shap_values(Xt))
        if self.n_jobs > 1 and len(Xt) >= PARALLEL_MIN_ROWS:
            chunks = np.array_split(Xt, min(self.n_jobs, len(Xt) // 50))
            parts = Parallel(n_jobs=self.n_jobs, backend="loky")(
                delayed(_tree_values)(self._shap, c) for c in chunks
            )
            return np.vstack(parts)
        return _tree_values(self._shap, Xt)

    def explain(self, X: pd.DataFrame) -> Explanation:
        X = X[self.features]
        Xt = self.transform(X)
        cols = self.column_values(Xt)
        values = cols @ self.agg
        output = raw_output(self.clf, Xt)
        gap = np.abs(self.base_value + values.sum(axis=1) - output)
        if len(gap) and float(gap.max()) > self.tolerance:
            raise AdditivityError(
                f"base value + sum(SHAP) differs from the model output by {gap.max():.2e} "
                f"(tolerance {self.tolerance:g})"
            )
        prob = np.asarray(self.model.predict_proba(X)[:, 1], dtype=float)
        return Explanation(
            features=self.features,
            shap_values=values,
            base_value=self.base_value,
            output=output,
            output_space=self.output_space,
            probability=prob,
            X=X,
            explainer=self.kind,
            meta={"max_additivity_gap": float(gap.max()) if len(gap) else 0.0},
        )


@dataclass
class ModelBundle:
    """A loaded model with what explaining it needs. ``explainer`` is built on first use."""

    model: Any
    metadata: dict[str, Any]
    background: pd.DataFrame
    explainer: ModelExplainer | None = None

    @property
    def features(self) -> list[str]:
        f = self.metadata["features"]
        return list(f["numeric"]) + list(f["categorical"])

    def get_explainer(self) -> ModelExplainer:
        if self.explainer is None:
            self.explainer = ModelExplainer(self.model, self.features, self.background)
        return self.explainer


def explain(model_bundle: ModelBundle, X: pd.DataFrame) -> Explanation:
    """Explain ``X`` (rows of the model's raw input features) for one model."""
    return model_bundle.get_explainer().explain(X)


__all__ = [
    "TOLERANCE",
    "AdditivityError",
    "Explanation",
    "ModelBundle",
    "ModelExplainer",
    "UnsupportedModelError",
    "explain",
    "explainer_kind",
    "raw_output",
]
