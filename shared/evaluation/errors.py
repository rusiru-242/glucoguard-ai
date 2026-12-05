"""False-positive / false-negative profiles at an operating point.

For each confusion-matrix cell (TP, FP, TN, FN) the profile gives the count, the mean predicted
risk, the mean of each numeric column and the share of each category of each categorical column,
so the report can say who the model misses and who it over-flags. Descriptive only.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

CELLS = ("tp", "fp", "tn", "fn")


def cells(y: np.ndarray, p: np.ndarray, threshold: float) -> np.ndarray:
    y = np.asarray(y).astype(int)
    flag = np.asarray(p, dtype=float) >= threshold
    out = np.where(flag, np.where(y == 1, "tp", "fp"), np.where(y == 1, "fn", "tn"))
    return np.asarray(out, dtype=object)


def error_profile(
    frame: pd.DataFrame,
    y: np.ndarray,
    p: np.ndarray,
    threshold: float,
    numeric: list[str],
    categorical: list[str],
    max_categories: int = 8,
) -> dict[str, Any]:
    c = cells(y, p, threshold)
    p = np.asarray(p, dtype=float)
    out: dict[str, Any] = {"threshold": float(threshold), "cells": {}}
    for cell in CELLS:
        m = c == cell
        sub = frame.loc[m]
        entry: dict[str, Any] = {
            "n": int(m.sum()),
            "mean_predicted": float(p[m].mean()) if m.any() else float("nan"),
            "numeric_mean": {
                col: float(pd.to_numeric(sub[col], errors="coerce").mean()) for col in numeric
            },
            "categorical_share": {},
        }
        for col in categorical:
            shares = sub[col].astype("string").fillna("Missing").value_counts(normalize=True)
            entry["categorical_share"][col] = {
                str(k): float(v) for k, v in shares.head(max_categories).items()
            }
        out["cells"][cell] = entry
    return out


__all__ = ["CELLS", "cells", "error_profile"]
