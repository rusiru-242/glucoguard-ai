"""Calibration and operating points for Module C (pre-registered rules, patient-grouped CV).

Calibrator: fitted on out-of-fold TRAIN probabilities from patient-grouped folds. Method: lowest
CV Brier on TRAIN (grouped folds over the OOF probabilities), but sigmoid whenever sigmoid and
isotonic differ by less than ``prefer_sigmoid_below``.

Operating points (VALIDATION, calibrated probabilities):
- ``min_sensitivity``: highest threshold with sensitivity >= target (primary);
- ``top_fraction``: the threshold that flags the top ``fraction`` of predicted risk (capacity).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline

from modules.complication_intelligence.training.calibration import choose_method
from modules.early_detection.training.calibration import CalibratedModel, Calibrator
from modules.early_detection.training.thresholds import choose_threshold
from modules.hospital_outcome.training.tuning import routing
from shared.evaluation.metrics import threshold_metrics


def grouped_folds(n_splits: int, seed: int) -> StratifiedGroupKFold:
    return StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)


def oof_probabilities(
    unfitted: Pipeline, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray, n_splits: int, seed: int
) -> np.ndarray:
    """Out-of-fold TRAIN probabilities; no patient in both the fit and predict part of a fold."""
    with routing():
        proba = cross_val_predict(
            clone(unfitted),
            X,
            y,
            cv=grouped_folds(n_splits, seed),
            method="predict_proba",
            params={"groups": groups},
            n_jobs=n_splits,
        )
    return np.asarray(proba[:, 1], dtype=float)


def cv_brier(
    p_oof: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    methods: list[str],
    n_splits: int,
    seed: int,
) -> dict[str, dict[str, float]]:
    cv = grouped_folds(n_splits, seed + 1)
    out: dict[str, dict[str, float]] = {}
    for method in ["none", *methods]:
        scores = []
        for fit_idx, ev_idx in cv.split(p_oof.reshape(-1, 1), y, groups):
            cal = Calibrator(method).fit(p_oof[fit_idx], y[fit_idx])
            scores.append(brier_score_loss(y[ev_idx], cal.transform(p_oof[ev_idx])))
        out[method] = {"mean": float(np.mean(scores)), "std": float(np.std(scores, ddof=1))}
    return out


@dataclass
class CalibrationResult:
    model: CalibratedModel
    method: str
    cv_brier: dict[str, dict[str, float]]
    rule: str


def calibrate(
    fitted_base: Pipeline,
    unfitted: Pipeline,
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    calib_cfg: dict[str, Any],
    seed: int,
) -> CalibrationResult:
    n = int(calib_cfg["n_splits"])
    p_oof = oof_probabilities(unfitted, X, y, groups, n, seed)
    scores = cv_brier(p_oof, y, groups, list(calib_cfg["methods"]), n, seed)
    method = choose_method(scores, calib_cfg)
    diff = abs(scores["sigmoid"]["mean"] - scores["isotonic"]["mean"])
    rule = (
        f"CV Brier on TRAIN (patient-grouped): sigmoid {scores['sigmoid']['mean']:.5f}, isotonic "
        f"{scores['isotonic']['mean']:.5f} (difference {diff:.5f}); sigmoid if the difference "
        f"< {calib_cfg['prefer_sigmoid_below']}, otherwise the lower -> {method}"
    )
    calibrator = Calibrator(method).fit(p_oof, y)
    return CalibrationResult(CalibratedModel(fitted_base, calibrator), method, scores, rule)


def top_fraction_threshold(p: np.ndarray, fraction: float) -> float:
    """Threshold t such that ``p >= t`` flags the top ``fraction`` of rows (ties may add a few)."""
    p = np.sort(np.asarray(p, dtype=float))[::-1]
    k = max(1, int(round(fraction * len(p))))
    return float(p[k - 1])


def operating_point(y: np.ndarray, p: np.ndarray, rule: dict[str, Any]) -> dict[str, Any]:
    """Threshold from a pre-registered rule + metrics at it (incl. lift = PPV / prevalence)."""
    if rule["rule"] == "min_sensitivity":
        thr = choose_threshold(y, p, rule)
    elif rule["rule"] == "top_fraction":
        thr = top_fraction_threshold(p, float(rule["fraction"]))
    else:
        raise ValueError(f"unknown operating-point rule {rule['rule']!r}")
    m = threshold_metrics(y, p, thr)
    prevalence = float(np.mean(y))
    m["lift"] = m["precision"] / prevalence if prevalence > 0 else float("nan")
    return {"threshold": thr, "rule": dict(rule), "metrics": m}


__all__ = [
    "CalibrationResult",
    "calibrate",
    "cv_brier",
    "grouped_folds",
    "oof_probabilities",
    "operating_point",
    "top_fraction_threshold",
]
