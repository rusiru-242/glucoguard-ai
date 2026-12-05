"""Probability calibration using TRAIN only (equivalent to sklearn's ``ensemble=False``).

1. Out-of-fold (OOF) probabilities of the tuned pipeline on TRAIN (stratified k-fold).
2. For each method (sigmoid / isotonic), the CV Brier score of a calibrator fitted on the OOF
   probabilities of k-1 folds and scored on the remaining fold. Lowest Brier wins.
3. Final model = base pipeline fitted on all of TRAIN + the chosen calibrator fitted on all
   OOF probabilities. A single base model keeps later SHAP explanations simple.

Survey weights (when the weighted variant is kept) are used both for the base model and the
calibrator.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

EPS = 1e-6


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    return np.log(p / (1 - p)).reshape(-1, 1)


class Calibrator:
    """Maps uncalibrated probabilities to calibrated ones (``sigmoid``, ``isotonic``, ``none``)."""

    def __init__(self, method: str) -> None:
        if method not in {"sigmoid", "isotonic", "none"}:
            raise ValueError(f"unknown calibration method {method!r}")
        self.method = method
        self.model_: Any = None

    def fit(self, p: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> Calibrator:
        if self.method == "sigmoid":  # Platt scaling on the log-odds
            self.model_ = LogisticRegression(C=1e6, max_iter=1000).fit(
                _logit(p), y, sample_weight=w
            )
        elif self.method == "isotonic":
            self.model_ = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(
                np.asarray(p, dtype=float), y, sample_weight=w
            )
        return self

    def transform(self, p: np.ndarray) -> np.ndarray:
        if self.method == "sigmoid":
            return np.asarray(self.model_.predict_proba(_logit(p))[:, 1], dtype=float)
        if self.method == "isotonic":
            return np.asarray(self.model_.predict(np.asarray(p, dtype=float)), dtype=float)
        return np.asarray(p, dtype=float)


class CalibratedModel:
    """Fitted base pipeline + calibrator. ``predict_proba`` returns calibrated probabilities."""

    classes_ = np.array([0, 1])

    def __init__(self, base: Pipeline, calibrator: Calibrator) -> None:
        self.base = base
        self.calibrator = calibrator

    @property
    def method(self) -> str:
        return self.calibrator.method

    def predict_uncalibrated(self, X: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.base.predict_proba(X)[:, 1], dtype=float)

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        p = self.calibrator.transform(self.predict_uncalibrated(X))
        return np.column_stack([1 - p, p])


def _fit_params(w: np.ndarray | None) -> dict[str, Any]:
    return {} if w is None else {"clf__sample_weight": w}


def oof_probabilities(
    pipeline: Pipeline,
    X: pd.DataFrame,
    y: np.ndarray,
    w: np.ndarray | None,
    n_splits: int,
    seed: int,
) -> np.ndarray:
    """Out-of-fold probabilities on TRAIN (preprocessing refitted inside each fold)."""
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    proba = cross_val_predict(
        clone(pipeline), X, y, cv=cv, method="predict_proba", params=_fit_params(w)
    )
    return np.asarray(proba[:, 1], dtype=float)


def cv_brier(
    p_oof: np.ndarray,
    y: np.ndarray,
    w: np.ndarray | None,
    methods: list[str],
    n_splits: int,
    seed: int,
) -> dict[str, dict[str, float]]:
    """CV Brier (mean, std) of each method's calibrator over the OOF probabilities."""
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed + 1)
    out: dict[str, dict[str, float]] = {}
    for method in ["none", *methods]:
        scores = []
        for fit_idx, eval_idx in cv.split(p_oof.reshape(-1, 1), y):
            wf = None if w is None else w[fit_idx]
            we = None if w is None else w[eval_idx]
            cal = Calibrator(method).fit(p_oof[fit_idx], y[fit_idx], wf)
            scores.append(
                brier_score_loss(y[eval_idx], cal.transform(p_oof[eval_idx]), sample_weight=we)
            )
        out[method] = {"mean": float(np.mean(scores)), "std": float(np.std(scores, ddof=1))}
    return out


@dataclass
class CalibrationResult:
    model: CalibratedModel
    method: str
    cv_brier: dict[str, dict[str, float]]


def calibrate(
    fitted_base: Pipeline,
    unfitted: Pipeline,
    X: pd.DataFrame,
    y: np.ndarray,
    w: np.ndarray | None,
    calib_cfg: dict[str, Any],
    seed: int,
) -> CalibrationResult:
    """Choose the method by CV Brier on TRAIN and attach the calibrator to ``fitted_base``."""
    n_splits = int(calib_cfg["n_splits"])
    methods = list(calib_cfg["methods"])
    p_oof = oof_probabilities(unfitted, X, y, w, n_splits, seed)
    scores = cv_brier(p_oof, y, w, methods, n_splits, seed)
    method = min(methods, key=lambda m: scores[m]["mean"])
    calibrator = Calibrator(method).fit(p_oof, y, w)
    return CalibrationResult(CalibratedModel(fitted_base, calibrator), method, scores)


__all__ = [
    "CalibratedModel",
    "CalibrationResult",
    "Calibrator",
    "calibrate",
    "cv_brier",
    "oof_probabilities",
]
