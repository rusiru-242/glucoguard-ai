"""Bootstrap CIs (rows or patients), paired and independent differences, threshold metrics."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from shared.evaluation.bootstrap import (
    at_threshold,
    bootstrap_ci_all,
    independent_diff,
    paired_diff,
    resample_counts,
    roc_auc,
    standard_metrics,
)


def _data(n: int = 600, seed: int = 0, signal: float = 1.5) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    y = (rng.random(n) < 1 / (1 + np.exp(-(signal * x - 1)))).astype(int)
    p = 1 / (1 + np.exp(-(signal * x - 1)))
    return y, p


def test_resample_counts_rows_and_groups() -> None:
    y = np.array([0, 1] * 50)
    draws = resample_counts(y, 20, seed=1)
    assert len(draws) == 20 and all(d.sum() == len(y) for d in draws)
    groups = np.repeat(np.arange(25), 4)  # 25 patients x 4 encounters
    for d in resample_counts(y, 20, seed=1, groups=groups):
        per_group = d.reshape(25, 4)
        assert (per_group == per_group[:, :1]).all()  # a patient's rows are drawn together
        assert d.sum() == len(y)


def test_counts_as_weights_equal_duplicated_rows() -> None:
    y, p = _data(200)
    w = resample_counts(y, 1, seed=3)[0]
    idx = np.repeat(np.arange(len(y)), w.astype(int))
    assert roc_auc(y, p, w) == pytest.approx(roc_auc_score(y[idx], p[idx]))


def test_bootstrap_ci_contains_estimate_and_is_reproducible() -> None:
    y, p = _data()
    a = bootstrap_ci_all(y, p, standard_metrics(0.3), n=200, seed=5)
    b = bootstrap_ci_all(y, p, standard_metrics(0.3), n=200, seed=5)
    assert a == b
    for k, r in a.items():
        assert r["low"] <= r["estimate"] <= r["high"], k
    assert a["roc_auc"]["estimate"] == pytest.approx(roc_auc_score(y, p))
    assert a["sensitivity"]["estimate"] == pytest.approx(((p >= 0.3) & (y == 1)).sum() / y.sum())


def test_paired_difference_of_identical_models_is_zero() -> None:
    y, p = _data()
    d = paired_diff(y, p, p, {"roc_auc": roc_auc}, n=100, seed=0)["roc_auc"]
    assert d["estimate"] == 0 and d["low"] == 0 and d["high"] == 0


def test_paired_difference_detects_a_better_model() -> None:
    y, p = _data(1500)
    noisy = p + np.random.default_rng(9).normal(0, 0.3, len(p))
    d = paired_diff(y, p, noisy, {"roc_auc": roc_auc}, n=200, seed=0)["roc_auc"]
    assert d["estimate"] > 0 and d["low"] > 0


def test_independent_difference_reports_both_sets() -> None:
    y1, p1 = _data(800, seed=1, signal=2.0)
    y2, p2 = _data(800, seed=2, signal=0.7)
    d = independent_diff(y1, p1, y2, p2, {"roc_auc": roc_auc}, n=200, seed=0)["roc_auc"]
    assert d["set_1"] == pytest.approx(roc_auc_score(y1, p1))
    assert d["set_2"] == pytest.approx(roc_auc_score(y2, p2))
    assert d["estimate"] == pytest.approx(d["set_1"] - d["set_2"])
    assert d["low"] > 0  # a clearly weaker second set


def test_at_threshold_matches_confusion_matrix() -> None:
    y = np.array([1, 1, 0, 0, 1, 0])
    p = np.array([0.9, 0.2, 0.8, 0.1, 0.6, 0.4])
    assert at_threshold("sensitivity", 0.5)(y, p, None) == pytest.approx(2 / 3)
    assert at_threshold("ppv", 0.5)(y, p, None) == pytest.approx(2 / 3)
    assert at_threshold("specificity", 0.5)(y, p, None) == pytest.approx(2 / 3)
    assert at_threshold("flagged_share", 0.5)(y, p, None) == pytest.approx(0.5)
