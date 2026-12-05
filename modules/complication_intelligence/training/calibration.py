"""Calibration for Module B with the pre-registered method rule.

Reuses Module A's out-of-fold calibration (base model on all of TRAIN, calibrator on
out-of-fold TRAIN probabilities). Rule: lowest CV Brier on TRAIN, but sigmoid whenever
sigmoid and isotonic differ by less than ``prefer_sigmoid_below``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from modules.early_detection.training.calibration import (
    CalibratedModel,
    Calibrator,
    cv_brier,
    oof_probabilities,
)


def choose_method(scores: dict[str, dict[str, float]], calib_cfg: dict[str, Any]) -> str:
    methods = list(calib_cfg["methods"])
    best = min(methods, key=lambda m: scores[m]["mean"])
    if {"sigmoid", "isotonic"} <= set(methods):
        diff = abs(scores["sigmoid"]["mean"] - scores["isotonic"]["mean"])
        if diff < float(calib_cfg["prefer_sigmoid_below"]):
            return "sigmoid"
    return best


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
    calib_cfg: dict[str, Any],
    seed: int,
) -> CalibrationResult:
    n_splits = int(calib_cfg["n_splits"])
    p_oof = oof_probabilities(unfitted, X, y, None, n_splits, seed)
    scores = cv_brier(p_oof, y, None, list(calib_cfg["methods"]), n_splits, seed)
    method = choose_method(scores, calib_cfg)
    diff = abs(scores["sigmoid"]["mean"] - scores["isotonic"]["mean"])
    rule = (
        f"CV Brier on TRAIN: sigmoid {scores['sigmoid']['mean']:.5f}, isotonic "
        f"{scores['isotonic']['mean']:.5f} (difference {diff:.5f}); sigmoid if the difference "
        f"< {calib_cfg['prefer_sigmoid_below']}, otherwise the lower -> {method}"
    )
    calibrator = Calibrator(method).fit(p_oof, y)
    return CalibrationResult(CalibratedModel(fitted_base, calibrator), method, scores, rule)


__all__ = ["CalibrationResult", "calibrate", "choose_method"]
