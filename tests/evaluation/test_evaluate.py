"""Per-model evaluation: every part of the pre-registered plan, val->test drop, comparison."""

from __future__ import annotations

import numpy as np
import pytest

from shared.evaluation.evaluate import (
    best_alternative,
    compare_paired,
    discrimination_only,
    evaluate_binary,
    load_plan,
    val_vs_test,
)


def _data(n: int = 600, seed: int = 0, signal: float = 1.5) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    p = 1 / (1 + np.exp(-(signal * x - 1)))
    y = (rng.random(n) < p).astype(int)
    return y, p


@pytest.fixture(scope="module")
def plan() -> dict:
    cfg = load_plan()
    cfg["bootstrap"]["n"] = 200  # fast; the real run uses the plan's 1,000
    return cfg


def test_evaluate_binary_has_every_planned_part(plan: dict) -> None:
    y, p = _data()
    r = evaluate_binary(y, p, {"primary": 0.3, "capacity": 0.5}, plan, lift=True)
    assert set(r) >= {"discrimination", "brier", "calibration", "calibration_flags",
                      "operating_points", "decision_curve", "curves"}  # fmt: skip
    op = r["operating_points"]["primary"]
    assert op["confusion_matrix"]["tp"] + op["confusion_matrix"]["fn"] == y.sum()
    assert op["lift"] == pytest.approx(op["ppv"] / y.mean())
    assert {"sensitivity", "specificity", "ppv", "npv"} <= set(op["ci"])
    ts = [row["threshold"] for row in r["decision_curve"]]
    assert ts[0] == 0.05 and ts[-1] == 0.5 and len(ts) == 46


def test_evaluate_binary_patient_groups(plan: dict) -> None:
    y, p = _data(400)
    groups = np.repeat(np.arange(200), 2)
    r = evaluate_binary(y, p, {"primary": 0.3}, plan, groups=groups)
    assert r["groups"] == 200


def test_val_vs_test_flags_a_large_roc_auc_drop(plan: dict) -> None:
    yv, pv = _data(800, seed=1, signal=2.5)
    yt, pt = _data(800, seed=2, signal=0.6)
    r = val_vs_test(yv, pv, yt, pt, 0.3, plan)
    assert set(r["metrics"]) == set(plan["val_vs_test"]["metrics"])
    assert r["metrics"]["roc_auc"]["drop"] > 0.05 and r["roc_auc_drop_flagged"]
    same = val_vs_test(yv, pv, yv, pv, 0.3, plan)
    assert not same["roc_auc_drop_flagged"]


def test_discrimination_only_and_best_alternative(plan: dict) -> None:
    y, p = _data()
    r = discrimination_only(y, p, plan)
    assert r["roc_auc"]["low"] <= r["roc_auc"]["estimate"] <= r["roc_auc"]["high"]
    cv = {"logistic_regression": 0.70, "xgboost": 0.72, "lightgbm": 0.71}
    assert best_alternative(cv, "logistic_regression") == "xgboost"
    assert best_alternative(cv, "xgboost") == "lightgbm"
    assert best_alternative({"a": 0.5}, "a") is None


def test_compare_paired_reports_roc_and_pr(plan: dict) -> None:
    y, p = _data()
    d = compare_paired(y, p, p, plan)
    assert set(d) == {"roc_auc", "pr_auc"} and d["roc_auc"]["estimate"] == 0
