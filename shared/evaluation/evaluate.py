"""One model on one held-out set: every metric of the pre-registered plan.

:func:`evaluate_binary` returns a JSON-able dict with discrimination (bootstrap CIs),
Brier, calibration, metrics at each stored operating point, decision curve and ROC / PR points.
:func:`val_vs_test` and :func:`compare_paired` add the validation-to-test drop and the paired
comparison with another model. Nothing here chooses a model or a threshold.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from shared.evaluation.bootstrap import (
    MetricFn,
    at_threshold,
    bootstrap_ci_all,
    independent_diff,
    paired_diff,
    pr_auc,
    roc_auc,
    standard_metrics,
)
from shared.evaluation.calibration import calibration_flags, calibration_summary
from shared.evaluation.curves import net_benefit, pr_points, roc_points, thresholds_from
from shared.evaluation.metrics import ranking_metrics, threshold_metrics
from shared.utilities.config import load_config

_RANKING: dict[str, MetricFn] = {"roc_auc": roc_auc, "pr_auc": pr_auc}


def load_plan(path: Path | str | None = None) -> dict[str, Any]:
    return load_config(path if path is not None else "evaluation_plan.yaml")


def _boot_cfg(plan: dict[str, Any]) -> tuple[int, float, int]:
    b = plan["bootstrap"]
    return int(b["n"]), float(b["ci"]), int(plan["seed"])


def _operating_point(
    y: np.ndarray,
    p: np.ndarray,
    threshold: float,
    plan: dict[str, Any],
    groups: np.ndarray | None,
    lift: bool,
) -> dict[str, Any]:
    n, ci, seed = _boot_cfg(plan)
    m = threshold_metrics(y, p, threshold)
    fns = {k: at_threshold(k, threshold) for k in ("sensitivity", "specificity", "ppv", "npv")}
    out = {
        "threshold": float(threshold),
        "sensitivity": m["recall"],
        "specificity": m["specificity"],
        "ppv": m["precision"],
        "npv": m["npv"],
        "f1": m["f1"],
        "accuracy": m["accuracy"],
        "flagged_share": m["positive_rate"],
        "confusion_matrix": m["confusion_matrix"],
        "ci": bootstrap_ci_all(y, p, fns, n, ci, seed, groups),
    }
    if lift:
        prev = float(np.mean(y))
        out["lift"] = m["precision"] / prev if prev > 0 else float("nan")
    return out


def evaluate_binary(
    y: np.ndarray,
    p: np.ndarray,
    thresholds: dict[str, float],
    plan: dict[str, Any],
    groups: np.ndarray | None = None,
    lift: bool = False,
) -> dict[str, Any]:
    """Full test evaluation of one model's probabilities at its stored thresholds."""
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    n, ci, seed = _boot_cfg(plan)
    cm = plan["metrics"]["calibration"]
    calib = calibration_summary(
        y,
        p,
        bins=int(cm["curve"]["bins"]),
        min_n=int(cm["curve"]["report_min_n"]),
        clip=(float(cm["clip_probabilities"][0]), float(cm["clip_probabilities"][1])),
    )
    grid = thresholds_from(plan["metrics"]["decision_curve"]["thresholds"])
    return {
        "n": int(len(y)),
        "positives": int(y.sum()),
        "prevalence": float(y.mean()),
        "groups": int(np.unique(groups).size) if groups is not None else None,
        "discrimination": bootstrap_ci_all(y, p, _RANKING, n, ci, seed, groups),
        "brier": ranking_metrics(y, p)["brier"],
        "calibration": calib,
        "calibration_flags": calibration_flags(calib, plan["calibration_problem_flags"]),
        "operating_points": {
            k: _operating_point(y, p, t, plan, groups, lift) for k, t in thresholds.items()
        },
        "decision_curve": net_benefit(y, p, grid),
        "curves": {"roc": roc_points(y, p), "pr": pr_points(y, p)},
    }


def discrimination_only(
    y: np.ndarray, p: np.ndarray, plan: dict[str, Any], groups: np.ndarray | None = None
) -> dict[str, Any]:
    """ROC-AUC / PR-AUC with CIs plus Brier (secondary candidates, sanity checks)."""
    n, ci, seed = _boot_cfg(plan)
    y = np.asarray(y).astype(int)
    return {
        "n": int(len(y)),
        "positives": int(y.sum()),
        **bootstrap_ci_all(y, p, _RANKING, n, ci, seed, groups),
        "brier": ranking_metrics(y, p)["brier"],
    }


def val_vs_test(
    y_val: np.ndarray,
    p_val: np.ndarray,
    y_test: np.ndarray,
    p_test: np.ndarray,
    threshold: float,
    plan: dict[str, Any],
    groups_val: np.ndarray | None = None,
    groups_test: np.ndarray | None = None,
) -> dict[str, Any]:
    """Validation minus test per metric (independent bootstraps) and the ROC-AUC drop flag."""
    n, ci, seed = _boot_cfg(plan)
    fns = standard_metrics(threshold)
    wanted = plan["val_vs_test"]["metrics"]
    diffs = independent_diff(
        y_val,
        p_val,
        y_test,
        p_test,
        {k: fns[k] for k in wanted},
        n,
        ci,
        seed,
        groups_val,
        groups_test,
    )
    rows = {
        k: {
            "validation": d["set_1"],
            "test": d["set_2"],
            "drop": d["estimate"],
            "low": d["low"],
            "high": d["high"],
        }
        for k, d in diffs.items()
    }
    limit = float(plan["val_vs_test"]["flag_roc_auc_drop_above"])
    drop = rows["roc_auc"]["drop"]
    return {
        "threshold": float(threshold),
        "metrics": rows,
        "roc_auc_drop_flagged": bool(drop > limit),
        "flag_limit": limit,
    }


def compare_paired(
    y: np.ndarray,
    p_a: np.ndarray,
    p_b: np.ndarray,
    plan: dict[str, Any],
    groups: np.ndarray | None = None,
) -> dict[str, Any]:
    """metric(a) - metric(b) with paired bootstrap CIs (reported only)."""
    n, ci, seed = _boot_cfg(plan)
    fns: dict[str, MetricFn] = {"roc_auc": roc_auc, "pr_auc": pr_auc}
    return paired_diff(y, p_a, p_b, fns, n, ci, seed, groups)


def best_alternative(cv_means: dict[str, float], selected: str) -> str | None:
    """Non-selected candidate with the highest CV mean on TRAIN (fixed before testing)."""
    others = {k: v for k, v in cv_means.items() if k != selected}
    return max(others, key=lambda k: others[k]) if others else None


__all__ = [
    "best_alternative",
    "compare_paired",
    "discrimination_only",
    "evaluate_binary",
    "load_plan",
    "val_vs_test",
]
