"""Subgroup tables with the pre-registered flag rule.

A group is flagged only if its ROC-AUC is more than ``gap`` below the model's overall ROC-AUC
AND it has at least ``min_positives`` positives; every group is reported with n and positives.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from shared.evaluation.metrics import ranking_metrics, threshold_metrics


def subgroup_table(
    y: np.ndarray,
    p: np.ndarray,
    values: pd.Series | np.ndarray,
    variable: str,
    threshold: float,
    overall_auc: float,
    gap: float,
    min_positives: int,
) -> list[dict[str, Any]]:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    labels = pd.Series(values).astype("string").fillna("Missing").to_numpy()
    rows = []
    for g in sorted(pd.unique(labels)):
        m = labels == g
        yg, pg = y[m], p[m]
        pos = int(yg.sum())
        rank = ranking_metrics(yg, pg)
        at = threshold_metrics(yg, pg, threshold)
        below = bool(np.isfinite(rank["roc_auc"]) and rank["roc_auc"] < overall_auc - gap)
        rows.append(
            {
                "variable": variable,
                "group": str(g),
                "n": int(m.sum()),
                "positives": pos,
                "prevalence": rank["prevalence"],
                "roc_auc": rank["roc_auc"],
                "pr_auc": rank["pr_auc"],
                "mean_predicted": float(pg.mean()),
                "observed": float(yg.mean()),
                "sensitivity": at["recall"],
                "ppv": at["precision"],
                "gap_to_overall": float(overall_auc - rank["roc_auc"]),
                "below_gap": below,
                "flagged": below and pos >= min_positives,
                "too_few_positives": pos < min_positives,
            }
        )
    return rows


__all__ = ["subgroup_table"]
