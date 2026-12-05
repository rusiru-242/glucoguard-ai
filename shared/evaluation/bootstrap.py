"""Bootstrap confidence intervals for any set of metrics, computed on shared resamples.

Every resample is a vector of per-row counts (how often each row was drawn). With ``groups``
(e.g. ``patient_nbr``) whole groups are drawn, so all rows of one patient stay together. A metric
computed with the counts as sample weights equals the metric on the resample with duplicated
rows. Resamples without both classes are redrawn.

- :func:`bootstrap_stats`: point estimates and per-resample values of several metrics.
- :func:`summarise`: percentile CI from those values.
- :func:`bootstrap_ci_all`, :func:`paired_diff`, :func:`independent_diff`: the three uses in the
  evaluation (one set, two models on one set, the same model on two independent sets).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from shared.evaluation.metrics import threshold_metrics

MetricFn = Callable[[np.ndarray, np.ndarray, np.ndarray | None], float]


def _masked(fn: Any, y: np.ndarray, p: np.ndarray, w: np.ndarray | None) -> float:
    if w is None:
        return float(fn(y, p))
    m = w > 0
    return float(fn(y[m], p[m], sample_weight=w[m]))


def roc_auc(y: np.ndarray, p: np.ndarray, w: np.ndarray | None = None) -> float:
    return _masked(roc_auc_score, y, p, w)


def pr_auc(y: np.ndarray, p: np.ndarray, w: np.ndarray | None = None) -> float:
    return _masked(average_precision_score, y, p, w)


def brier(y: np.ndarray, p: np.ndarray, w: np.ndarray | None = None) -> float:
    return _masked(brier_score_loss, y, p, w)


AT_THRESHOLD = {
    "sensitivity": "recall",
    "specificity": "specificity",
    "ppv": "precision",
    "npv": "npv",
    "f1": "f1",
    "accuracy": "accuracy",
    "flagged_share": "positive_rate",
}


def at_threshold(name: str, threshold: float) -> MetricFn:
    """Metric function for one threshold metric (``sensitivity``, ``ppv``, ...)."""
    key = AT_THRESHOLD[name]

    def fn(y: np.ndarray, p: np.ndarray, w: np.ndarray | None = None) -> float:
        return float(threshold_metrics(y, p, threshold, w)[key])

    return fn


def standard_metrics(threshold: float | None = None) -> dict[str, MetricFn]:
    """ROC-AUC, PR-AUC, Brier, and (with a threshold) sensitivity, specificity, PPV."""
    out: dict[str, MetricFn] = {"roc_auc": roc_auc, "pr_auc": pr_auc, "brier": brier}
    if threshold is not None:
        for name in ("sensitivity", "specificity", "ppv"):
            out[name] = at_threshold(name, threshold)
    return out


def resample_counts(
    y: np.ndarray, n: int, seed: int, groups: np.ndarray | None = None
) -> list[np.ndarray]:
    """``n`` bootstrap resamples as per-row draw counts; rows or whole groups; both classes."""
    y = np.asarray(y).astype(int)
    rng = np.random.default_rng(seed)
    if groups is None:
        codes = np.arange(len(y))
    else:
        codes = np.unique(np.asarray(groups), return_inverse=True)[1].ravel()
    n_units = int(codes.max()) + 1 if len(codes) else 0
    out: list[np.ndarray] = []
    while len(out) < n:
        counts = np.bincount(rng.integers(0, n_units, n_units), minlength=n_units)
        w = counts[codes].astype(float)
        pos = float(w[y == 1].sum())
        if 0 < pos < float(w.sum()):
            out.append(w)
    return out


def bootstrap_stats(
    y: np.ndarray,
    p: np.ndarray,
    metrics: dict[str, MetricFn],
    n: int,
    seed: int,
    groups: np.ndarray | None = None,
) -> tuple[dict[str, float], dict[str, np.ndarray]]:
    """Point estimates and per-resample values (same resamples for every metric)."""
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    est = {k: fn(y, p, None) for k, fn in metrics.items()}
    draws = resample_counts(y, n, seed, groups)
    stats = {k: np.array([fn(y, p, w) for w in draws]) for k, fn in metrics.items()}
    return est, stats


def summarise(estimate: float, stats: np.ndarray, ci: float) -> dict[str, Any]:
    a = (1 - ci) / 2
    ok = stats[np.isfinite(stats)]
    if len(ok) == 0:
        return {"estimate": float(estimate), "low": float("nan"), "high": float("nan"), "n": 0}
    return {
        "estimate": float(estimate),
        "low": float(np.quantile(ok, a)),
        "high": float(np.quantile(ok, 1 - a)),
        "n": int(len(ok)),
    }


def bootstrap_ci_all(
    y: np.ndarray,
    p: np.ndarray,
    metrics: dict[str, MetricFn],
    n: int = 1000,
    ci: float = 0.95,
    seed: int = 0,
    groups: np.ndarray | None = None,
) -> dict[str, dict[str, Any]]:
    est, stats = bootstrap_stats(y, p, metrics, n, seed, groups)
    return {k: summarise(est[k], stats[k], ci) for k in metrics}


def paired_diff(
    y: np.ndarray,
    p_a: np.ndarray,
    p_b: np.ndarray,
    metrics: dict[str, MetricFn],
    n: int = 1000,
    ci: float = 0.95,
    seed: int = 0,
    groups: np.ndarray | None = None,
) -> dict[str, dict[str, Any]]:
    """metric(a) - metric(b) on the same rows and the same resamples."""
    y = np.asarray(y).astype(int)
    p_a = np.asarray(p_a, dtype=float)
    p_b = np.asarray(p_b, dtype=float)
    draws = resample_counts(y, n, seed, groups)
    out = {}
    for k, fn in metrics.items():
        est = fn(y, p_a, None) - fn(y, p_b, None)
        diffs = np.array([fn(y, p_a, w) - fn(y, p_b, w) for w in draws])
        out[k] = summarise(est, diffs, ci)
    return out


def independent_diff(
    y_1: np.ndarray,
    p_1: np.ndarray,
    y_2: np.ndarray,
    p_2: np.ndarray,
    metrics: dict[str, MetricFn],
    n: int = 1000,
    ci: float = 0.95,
    seed: int = 0,
    groups_1: np.ndarray | None = None,
    groups_2: np.ndarray | None = None,
) -> dict[str, dict[str, Any]]:
    """metric(set 1) - metric(set 2) for two independent samples (e.g. validation - test).

    Each set is resampled on its own (seeds ``seed`` and ``seed + 1``) and the i-th resample
    values are subtracted, giving the bootstrap distribution of the difference.
    """
    e1, s1 = bootstrap_stats(y_1, p_1, metrics, n, seed, groups_1)
    e2, s2 = bootstrap_stats(y_2, p_2, metrics, n, seed + 1, groups_2)
    out = {}
    for k in metrics:
        row = summarise(e1[k] - e2[k], s1[k] - s2[k], ci)
        row.update({"set_1": float(e1[k]), "set_2": float(e2[k])})
        out[k] = row
    return out


__all__ = [
    "AT_THRESHOLD",
    "MetricFn",
    "at_threshold",
    "bootstrap_ci_all",
    "bootstrap_stats",
    "brier",
    "independent_diff",
    "paired_diff",
    "pr_auc",
    "resample_counts",
    "roc_auc",
    "standard_metrics",
    "summarise",
]
