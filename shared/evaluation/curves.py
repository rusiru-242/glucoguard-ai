"""Decision curves and ROC / precision-recall points for figures and the dashboard JSON."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import precision_recall_curve, roc_curve


def thresholds_from(spec: dict[str, float]) -> np.ndarray:
    """``{"start", "stop", "step"}`` -> inclusive grid, rounded to avoid float drift."""
    n = int(round((float(spec["stop"]) - float(spec["start"])) / float(spec["step"]))) + 1
    return np.round(float(spec["start"]) + float(spec["step"]) * np.arange(n), 10)


def net_benefit(
    y: np.ndarray, p: np.ndarray, thresholds: np.ndarray, w: np.ndarray | None = None
) -> list[dict[str, float]]:
    """Net benefit of "treat if p >= t" vs treat-all and treat-none, per threshold ``t``.

    NB = TP/N - FP/N * t / (1 - t). Treat-all: prevalence - (1 - prevalence) * t / (1 - t).
    """
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    ww = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    total = ww.sum()
    prev = float(ww[y == 1].sum() / total)
    rows = []
    for t in thresholds:
        odds = float(t) / (1 - float(t))
        flag = p >= t
        tp = float(ww[flag & (y == 1)].sum()) / total
        fp = float(ww[flag & (y == 0)].sum()) / total
        rows.append(
            {
                "threshold": float(t),
                "model": tp - fp * odds,
                "treat_all": prev - (1 - prev) * odds,
                "treat_none": 0.0,
            }
        )
    return rows


def _thin(n: int, max_points: int) -> np.ndarray:
    if n <= max_points:
        return np.arange(n)
    return np.unique(np.linspace(0, n - 1, max_points).round().astype(int))


def roc_points(y: np.ndarray, p: np.ndarray, max_points: int = 200) -> dict[str, list[float]]:
    fpr, tpr, _ = roc_curve(np.asarray(y).astype(int), np.asarray(p, dtype=float))
    i = _thin(len(fpr), max_points)
    return {"fpr": [float(v) for v in fpr[i]], "tpr": [float(v) for v in tpr[i]]}


def pr_points(y: np.ndarray, p: np.ndarray, max_points: int = 200) -> dict[str, Any]:
    precision, recall, _ = precision_recall_curve(
        np.asarray(y).astype(int), np.asarray(p, dtype=float)
    )
    i = _thin(len(recall), max_points)
    return {
        "recall": [float(v) for v in recall[i]],
        "precision": [float(v) for v in precision[i]],
        "prevalence": float(np.mean(y)),
    }


__all__ = ["net_benefit", "pr_points", "roc_points", "thresholds_from"]
