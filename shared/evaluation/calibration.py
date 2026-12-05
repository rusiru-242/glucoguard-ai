"""Calibration on a held-out set: in-the-large, observed/expected, intercept, slope and curve.

- calibration-in-the-large = observed prevalence - mean predicted risk (0 = right on average);
- observed / expected ratio = observed prevalence / mean predicted risk (1 = right on average);
- slope = coefficient ``b`` of ``logit P(y=1) = a + b * logit(p)`` (1 = ideal, < 1 = predictions
  too extreme, > 1 = too modest);
- intercept = ``a`` of ``logit P(y=1) = a + logit(p)`` (slope fixed at 1, logit(p) as offset).

Both logistic models are unpenalised and fitted by Newton-Raphson (IRLS).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from shared.evaluation.metrics import calibration_table, max_calibration_error


def logit(p: np.ndarray, clip: tuple[float, float] = (1e-6, 1 - 1e-6)) -> np.ndarray:
    q = np.clip(np.asarray(p, dtype=float), clip[0], clip[1])
    return np.log(q / (1 - q))


def fit_logistic(
    X: np.ndarray,
    y: np.ndarray,
    w: np.ndarray | None = None,
    offset: np.ndarray | None = None,
    max_iter: int = 100,
    tol: float = 1e-10,
) -> np.ndarray:
    """Unpenalised (weighted) logistic regression coefficients by IRLS; NaN if not converged."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ww = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    off = np.zeros(len(y)) if offset is None else np.asarray(offset, dtype=float)
    beta = np.zeros(X.shape[1])
    for _ in range(max_iter):
        mu = 1.0 / (1.0 + np.exp(-(X @ beta + off)))
        grad = X.T @ (ww * (y - mu))
        hess = X.T @ (X * (ww * mu * (1 - mu))[:, None])
        try:
            step = np.linalg.solve(hess, grad)
        except np.linalg.LinAlgError:
            return np.full(X.shape[1], np.nan)
        beta = beta + step
        if np.max(np.abs(step)) < tol:
            return beta
    return np.full(X.shape[1], np.nan)


def calibration_summary(
    y: np.ndarray,
    p: np.ndarray,
    w: np.ndarray | None = None,
    bins: int = 10,
    min_n: int = 50,
    clip: tuple[float, float] = (1e-6, 1 - 1e-6),
) -> dict[str, Any]:
    y = np.asarray(y).astype(float)
    p = np.asarray(p, dtype=float)
    observed = float(np.average(y, weights=w))
    expected = float(np.average(p, weights=w))
    lp = logit(p, clip)
    a_b = fit_logistic(np.column_stack([np.ones(len(y)), lp]), y, w)
    a_only = fit_logistic(np.ones((len(y), 1)), y, w, offset=lp)
    curve = calibration_table(y, p, bins, w)
    return {
        "observed": observed,
        "expected": expected,
        "in_the_large": observed - expected,
        "observed_expected_ratio": observed / expected if expected > 0 else float("nan"),
        "intercept": float(a_only[0]),
        "slope": float(a_b[1]),
        "curve": curve,
        "curve_bins": bins,
        "max_bin_error": max_calibration_error(curve, min_n),
        "max_bin_error_min_n": min_n,
    }


def calibration_flags(summary: dict[str, Any], rules: dict[str, Any]) -> list[str]:
    """Pre-registered calibration problem flags (reported, never acted on)."""
    out = []
    lo, hi = rules["observed_expected_ratio_outside"]
    oe = summary["observed_expected_ratio"]
    if np.isfinite(oe) and not lo <= oe <= hi:
        out.append(f"observed/expected {oe:.2f} outside [{lo}, {hi}]")
    lo, hi = rules["slope_outside"]
    s = summary["slope"]
    if not np.isfinite(s):
        out.append("calibration slope could not be estimated")
    elif not lo <= s <= hi:
        out.append(f"calibration slope {s:.2f} outside [{lo}, {hi}]")
    e = summary["max_bin_error"]
    if np.isfinite(e) and e > float(rules["max_bin_error_above"]):
        out.append(
            f"max bin error {e:.3f} > {rules['max_bin_error_above']} "
            f"(bins with n >= {summary['max_bin_error_min_n']})"
        )
    return out


__all__ = ["calibration_flags", "calibration_summary", "fit_logistic", "logit"]
