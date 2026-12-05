"""Risk categorisation thresholds, chosen on VALIDATION and stored in model metadata."""

from __future__ import annotations

from typing import Any

import numpy as np

from shared.evaluation.metrics import threshold_for_sensitivity


def choose_threshold(y: np.ndarray, p: np.ndarray, rule: dict[str, Any]) -> float:
    """Apply a threshold rule from config to validation labels / probabilities."""
    if rule["rule"] == "min_sensitivity":
        return threshold_for_sensitivity(y, p, float(rule["target"]))
    raise ValueError(f"unknown threshold rule {rule['rule']!r}")


def categorise(p: np.ndarray, threshold: float, categories: dict[str, str]) -> np.ndarray:
    """``p >= threshold`` -> positive category, else negative category."""
    p = np.asarray(p, dtype=float)
    return np.where(p >= threshold, categories["positive"], categories["negative"])


__all__ = ["categorise", "choose_threshold"]
