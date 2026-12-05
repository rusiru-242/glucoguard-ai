"""Building blocks shared by the module evaluations (A, B, C).

- :func:`check_reproduced`: recomputed validation metric vs the stored one (stops the run for a
  selected model, marks a candidate "not reproduced");
- :func:`selected_block`: test metrics, val -> test drop, subgroups and FP/FN profile of a
  selected model at its stored thresholds;
- :func:`candidates_block`: every candidate on test (secondary) plus the paired comparison of the
  selected model with the best alternative (fixed by CV on TRAIN before testing).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from shared.evaluation.errors import error_profile
from shared.evaluation.evaluate import (
    best_alternative,
    compare_paired,
    discrimination_only,
    evaluate_binary,
    val_vs_test,
)
from shared.evaluation.subgroups import subgroup_table

SELECTED_TOLERANCE = 1e-6
CANDIDATE_TOLERANCE = 1e-3


class ReproductionError(RuntimeError):
    """A saved selected model does not reproduce its stored validation metric."""


def check_reproduced(
    stored: float, recomputed: float, what: str, tolerance: float, strict: bool
) -> dict[str, Any]:
    diff = abs(float(stored) - float(recomputed))
    ok = bool(diff <= tolerance)
    if strict and not ok:
        raise ReproductionError(
            f"{what}: recomputed validation ROC-AUC {recomputed:.6f} != stored {stored:.6f}"
        )
    return {
        "stored": float(stored),
        "recomputed": float(recomputed),
        "abs_diff": diff,
        "tolerance": tolerance,
        "reproduced": ok,
    }


def selected_block(
    *,
    y_val: np.ndarray,
    p_val: np.ndarray,
    y_test: np.ndarray,
    p_test: np.ndarray,
    thresholds: dict[str, float],
    plan: dict[str, Any],
    subgroups: dict[str, pd.Series],
    frame_test: pd.DataFrame,
    numeric: list[str],
    categorical: list[str],
    groups_val: np.ndarray | None = None,
    groups_test: np.ndarray | None = None,
    lift: bool = False,
) -> dict[str, Any]:
    primary = float(thresholds["primary"])
    test = evaluate_binary(y_test, p_test, thresholds, plan, groups_test, lift)
    drop = val_vs_test(y_val, p_val, y_test, p_test, primary, plan, groups_val, groups_test)
    overall = test["discrimination"]["roc_auc"]["estimate"]
    sg = plan["subgroups"]
    rows: list[dict[str, Any]] = []
    for variable, values in subgroups.items():
        rows += subgroup_table(
            y_test,
            p_test,
            values,
            variable,
            primary,
            overall,
            float(sg["flag_auc_gap"]),
            int(sg["min_positives_to_flag"]),
        )
    return {
        "thresholds": {k: float(v) for k, v in thresholds.items()},
        "test": test,
        "val_vs_test": drop,
        "subgroups": rows,
        "flagged_subgroups": [f"{r['variable']}={r['group']}" for r in rows if r["flagged"]],
        "errors": error_profile(frame_test, y_test, p_test, primary, numeric, categorical),
    }


@dataclass
class Candidate:
    name: str
    cv_mean: float
    val_stored: float
    p_val: np.ndarray = field(repr=False)
    p_test: np.ndarray = field(repr=False)
    refitted: bool  # False for the selected model (saved artifact, uncalibrated output)


def candidates_block(
    candidates: list[Candidate],
    selected: str,
    y_val: np.ndarray,
    y_test: np.ndarray,
    plan: dict[str, Any],
    groups_test: np.ndarray | None = None,
) -> dict[str, Any]:
    """Secondary: all candidates (uncalibrated) on test + paired selected - best alternative."""
    from shared.evaluation.bootstrap import roc_auc

    table = {}
    for c in candidates:
        rep = check_reproduced(
            c.val_stored,
            roc_auc(np.asarray(y_val).astype(int), c.p_val),
            f"candidate {c.name}",
            CANDIDATE_TOLERANCE,
            strict=False,
        )
        table[c.name] = {
            "selected": c.name == selected,
            "refitted_from_stored_params": c.refitted,
            "cv_mean_primary_train": c.cv_mean,
            "validation": rep,
            "test": discrimination_only(y_test, c.p_test, plan, groups_test),
        }
    by_name = {c.name: c for c in candidates}
    alt = best_alternative({c.name: c.cv_mean for c in candidates}, selected)
    paired = None
    if alt is not None and selected in by_name:
        paired = {
            "selected": selected,
            "alternative": alt,
            "probabilities": "uncalibrated (both)",
            "difference": compare_paired(
                y_test, by_name[selected].p_test, by_name[alt].p_test, plan, groups_test
            ),
            "use": "reported only; never used to switch models",
        }
    return {"candidates": table, "best_alternative": alt, "paired_vs_best_alternative": paired}


__all__ = [
    "CANDIDATE_TOLERANCE",
    "Candidate",
    "ReproductionError",
    "SELECTED_TOLERANCE",
    "candidates_block",
    "check_reproduced",
    "selected_block",
]
