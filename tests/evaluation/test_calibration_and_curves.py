"""Calibration (in-the-large, slope, intercept, flags), decision curves, ROC / PR points."""

from __future__ import annotations

import numpy as np
import pytest

from shared.evaluation.calibration import (
    calibration_flags,
    calibration_summary,
    fit_logistic,
    logit,
)
from shared.evaluation.curves import net_benefit, pr_points, roc_points, thresholds_from
from shared.evaluation.evaluate import load_plan


def _calibrated(n: int = 20_000, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    p = 1 / (1 + np.exp(-rng.normal(-1, 1.2, n)))
    y = (rng.random(n) < p).astype(int)
    return y, p


def test_well_calibrated_predictions() -> None:
    y, p = _calibrated()
    s = calibration_summary(y, p)
    assert s["slope"] == pytest.approx(1.0, abs=0.06)
    assert s["intercept"] == pytest.approx(0.0, abs=0.05)
    assert s["in_the_large"] == pytest.approx(0.0, abs=0.01)
    assert s["observed_expected_ratio"] == pytest.approx(1.0, abs=0.04)
    assert calibration_flags(s, load_plan()["calibration_problem_flags"]) == []


def test_overconfident_predictions_have_slope_below_one() -> None:
    y, p = _calibrated()
    too_extreme = 1 / (1 + np.exp(-2 * logit(p)))  # logit doubled
    s = calibration_summary(y, too_extreme)
    assert s["slope"] == pytest.approx(0.5, abs=0.05)
    flags = calibration_flags(s, load_plan()["calibration_problem_flags"])
    assert any("slope" in f for f in flags)


def test_underpredicting_model_is_flagged_in_the_large() -> None:
    y, p = _calibrated()
    s = calibration_summary(y, p * 0.6)
    assert s["in_the_large"] > 0 and s["observed_expected_ratio"] > 1.25
    assert s["intercept"] > 0
    flags = calibration_flags(s, load_plan()["calibration_problem_flags"])
    assert any("observed/expected" in f for f in flags)


def test_fit_logistic_matches_known_coefficients() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(size=50_000)
    y = (rng.random(len(x)) < 1 / (1 + np.exp(-(0.5 + 1.5 * x)))).astype(int)
    a, b = fit_logistic(np.column_stack([np.ones(len(x)), x]), y)
    assert a == pytest.approx(0.5, abs=0.05) and b == pytest.approx(1.5, abs=0.05)


def test_net_benefit_formula() -> None:
    y = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 1])
    p = np.array([0.9, 0.6, 0.7, 0.1, 0.1, 0.1, 0.2, 0.2, 0.3, 0.2])
    row = net_benefit(y, p, np.array([0.25]))[0]
    tp, fp, n, odds = 2, 2, 10, 0.25 / 0.75  # flagged: 0.9, 0.6, 0.7, 0.3
    assert row["model"] == pytest.approx(tp / n - fp / n * odds)
    assert row["treat_all"] == pytest.approx(0.3 - 0.7 * odds)
    assert row["treat_none"] == 0.0


def test_threshold_grid_from_plan() -> None:
    grid = thresholds_from(load_plan()["metrics"]["decision_curve"]["thresholds"])
    assert grid[0] == 0.05 and grid[-1] == 0.5 and len(grid) == 46
    assert np.allclose(np.diff(grid), 0.01)


def test_curve_points_are_thinned_and_bounded() -> None:
    y, p = _calibrated(5000)
    roc = roc_points(y, p, max_points=100)
    assert len(roc["fpr"]) <= 100 and roc["fpr"][0] == 0.0 and roc["tpr"][-1] == 1.0
    pr = pr_points(y, p, max_points=100)
    assert len(pr["recall"]) <= 100 and pr["prevalence"] == pytest.approx(y.mean())
