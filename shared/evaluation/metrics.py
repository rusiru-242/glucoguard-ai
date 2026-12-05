"""Binary classification metrics, optionally survey-weighted.

All functions take true labels ``y`` (0/1), predicted probabilities ``p`` and optional sample
weights ``w``. With weights, rates are weighted (population estimates); confusion-matrix
counts are always reported unweighted (participants).
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve


def _safe(fn: Any, *args: Any, **kwargs: Any) -> float:
    try:
        return float(fn(*args, **kwargs))
    except ValueError:  # e.g. only one class present
        return float("nan")


def ranking_metrics(y: np.ndarray, p: np.ndarray, w: np.ndarray | None = None) -> dict[str, float]:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    both = len(np.unique(y)) == 2  # ROC-AUC / PR-AUC undefined with one class
    nan = float("nan")
    return {
        "roc_auc": _safe(roc_auc_score, y, p, sample_weight=w) if both else nan,
        "pr_auc": _safe(average_precision_score, y, p, sample_weight=w) if both else nan,
        "brier": _safe(brier_score_loss, y, p, sample_weight=w),
        "prevalence": float(np.average(y, weights=w)),
    }


def _div(a: float, b: float) -> float:
    return float(a / b) if b > 0 else float("nan")


def threshold_metrics(
    y: np.ndarray, p: np.ndarray, threshold: float, w: np.ndarray | None = None
) -> dict[str, Any]:
    """Metrics for ``predicted positive = p >= threshold``."""
    y = np.asarray(y).astype(int)
    pred = np.asarray(p, dtype=float) >= threshold
    ww = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    tp = float(ww[(pred) & (y == 1)].sum())
    fp = float(ww[(pred) & (y == 0)].sum())
    tn = float(ww[(~pred) & (y == 0)].sum())
    fn = float(ww[(~pred) & (y == 1)].sum())
    precision = _div(tp, tp + fp)
    recall = _div(tp, tp + fn)
    return {
        "threshold": float(threshold),
        "accuracy": _div(tp + tn, tp + tn + fp + fn),
        "precision": precision,  # PPV
        "recall": recall,  # sensitivity
        "specificity": _div(tn, tn + fp),
        "npv": _div(tn, tn + fn),
        "f1": _div(2 * precision * recall, precision + recall),
        "positive_rate": _div(tp + fp, tp + tn + fp + fn),  # share flagged
        "confusion_matrix": {
            "tp": int(((pred) & (y == 1)).sum()),
            "fp": int(((pred) & (y == 0)).sum()),
            "tn": int(((~pred) & (y == 0)).sum()),
            "fn": int(((~pred) & (y == 1)).sum()),
        },
    }


def threshold_for_sensitivity(y: np.ndarray, p: np.ndarray, target: float) -> float:
    """Highest threshold whose sensitivity (``p >= t``) is at least ``target``.

    The highest such threshold gives the best specificity at the required sensitivity.
    """
    if not 0 < target <= 1:
        raise ValueError("target sensitivity must be in (0, 1]")
    y = np.asarray(y).astype(int)
    if y.sum() == 0:
        raise ValueError("no positives: sensitivity is undefined")
    fpr, tpr, thr = roc_curve(y, np.asarray(p, dtype=float), drop_intermediate=False)
    ok = np.flatnonzero(tpr >= target - 1e-12)
    t = float(thr[ok[0]])
    return min(t, 1.0)  # roc_curve's first threshold is +inf


def calibration_table(
    y: np.ndarray, p: np.ndarray, n_bins: int = 10, w: np.ndarray | None = None
) -> list[dict[str, float]]:
    """Observed vs mean predicted risk in equal-width probability bins (empty bins skipped)."""
    y = np.asarray(y).astype(float)
    p = np.asarray(p, dtype=float)
    ww = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1], right=False), 0, n_bins - 1)
    rows = []
    for b in range(n_bins):
        m = idx == b
        if not m.any():
            continue
        rows.append(
            {
                "bin_low": float(edges[b]),
                "bin_high": float(edges[b + 1]),
                "n": int(m.sum()),
                "mean_predicted": float(np.average(p[m], weights=ww[m])),
                "observed": float(np.average(y[m], weights=ww[m])),
            }
        )
    return rows


def max_calibration_error(table: list[dict[str, float]], min_n: int = 50) -> float:
    errs = [abs(r["observed"] - r["mean_predicted"]) for r in table if r["n"] >= min_n]
    return float(max(errs)) if errs else float("nan")


_RANKERS = {"roc_auc": roc_auc_score, "pr_auc": average_precision_score}


def _boot_indices(y: np.ndarray, n: int, seed: int) -> list[np.ndarray]:
    """Bootstrap resamples (with replacement) that contain both classes."""
    rng = np.random.default_rng(seed)
    out: list[np.ndarray] = []
    while len(out) < n:
        idx = rng.integers(0, len(y), len(y))
        if 0 < y[idx].sum() < len(idx):
            out.append(idx)
    return out


def _boot_group_weights(y: np.ndarray, groups: np.ndarray, n: int, seed: int) -> list[np.ndarray]:
    """Cluster bootstrap: resample groups (e.g. patients) with replacement.

    Returns per-row weights = how many times the row's group was drawn; a weighted metric equals
    the metric on the resample with duplicated rows. Only resamples with both classes are kept.
    """
    codes = np.unique(np.asarray(groups), return_inverse=True)[1].ravel()
    n_groups = int(codes.max()) + 1 if len(codes) else 0
    rng = np.random.default_rng(seed)
    out: list[np.ndarray] = []
    while len(out) < n:
        counts = np.bincount(rng.integers(0, n_groups, n_groups), minlength=n_groups)
        w = counts[codes].astype(float)
        pos = float(w[y == 1].sum())
        if 0 < pos < float(w.sum()):
            out.append(w)
    return out


def _weighted(fn: Any, y: np.ndarray, p: np.ndarray, w: np.ndarray) -> float:
    m = w > 0
    return float(fn(y[m], p[m], sample_weight=w[m]))


def _ci(estimate: float, stats: np.ndarray, n: int, ci: float, resample: str) -> dict[str, Any]:
    a = (1 - ci) / 2
    return {
        "estimate": float(estimate),
        "low": float(np.quantile(stats, a)),
        "high": float(np.quantile(stats, 1 - a)),
        "n": int(n),
        **({"resample": resample} if resample != "row" else {}),
    }


def bootstrap_ci(
    y: np.ndarray,
    p: np.ndarray,
    metric: str,
    n: int = 1000,
    ci: float = 0.95,
    seed: int = 0,
    groups: np.ndarray | None = None,
) -> dict[str, Any]:
    """Percentile bootstrap CI of ROC-AUC or PR-AUC: ``{"estimate", "low", "high", "n"}``.

    With ``groups`` (e.g. patient ids) whole groups are resampled, so correlated rows of one
    patient stay together; the result then also carries ``"resample": "group"``.
    """
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    fn = _RANKERS[metric]
    if groups is None:
        stats = np.array([fn(y[i], p[i]) for i in _boot_indices(y, n, seed)])
        return _ci(fn(y, p), stats, n, ci, "row")
    ws = _boot_group_weights(y, np.asarray(groups), n, seed)
    stats = np.array([_weighted(fn, y, p, w) for w in ws])
    return _ci(fn(y, p), stats, n, ci, "group")


def paired_bootstrap_diff(
    y: np.ndarray,
    p_a: np.ndarray,
    p_b: np.ndarray,
    metric: str,
    n: int = 1000,
    ci: float = 0.95,
    seed: int = 0,
    groups: np.ndarray | None = None,
) -> dict[str, Any]:
    """CI of metric(a) - metric(b) on the same resamples (paired comparison).

    ``groups``: resample whole groups (patients) instead of rows, as in :func:`bootstrap_ci`.
    """
    y = np.asarray(y).astype(int)
    p_a = np.asarray(p_a, dtype=float)
    p_b = np.asarray(p_b, dtype=float)
    fn = _RANKERS[metric]
    est = fn(y, p_a) - fn(y, p_b)
    if groups is None:
        diffs = np.array([fn(y[i], p_a[i]) - fn(y[i], p_b[i]) for i in _boot_indices(y, n, seed)])
        return _ci(est, diffs, n, ci, "row")
    ws = _boot_group_weights(y, np.asarray(groups), n, seed)
    diffs = np.array([_weighted(fn, y, p_a, w) - _weighted(fn, y, p_b, w) for w in ws])
    return _ci(est, diffs, n, ci, "group")


__all__ = [
    "bootstrap_ci",
    "paired_bootstrap_diff",
    "calibration_table",
    "max_calibration_error",
    "ranking_metrics",
    "threshold_for_sensitivity",
    "threshold_metrics",
]
