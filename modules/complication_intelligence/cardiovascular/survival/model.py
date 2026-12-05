"""EXPLORATORY cardiovascular-mortality survival model (penalised Cox PH, lifelines).

Dataset ``cardiovascular_survival`` (NHANES 2011-2016 TRAIN / VALIDATION linked to the public-use
mortality files): event = cardiovascular death, other deaths censored. Few events, so the model
is exploratory: it is never used for model selection or performance claims, and the predictor
returns it only with ``include_exploratory=True``.

Steps (TRAIN only unless stated): derive binary predictors -> median-impute + standardise ->
ridge penalizer chosen by k-fold CV C-index -> refit -> Schoenfeld proportional-hazards test ->
VALIDATION C-index with bootstrap CI and 5-year calibration by predicted-risk groups.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import proportional_hazard_test
from lifelines.utils import concordance_index
from sklearn.model_selection import StratifiedKFold

DERIVED = {
    "male": ("RIAGENDR", {"male"}),
    "current_smoker": ("smoking_status", {"current"}),
    "insulin_treated": ("diabetes_treatment", {"insulin_only", "insulin_and_pills"}),
}


def derive_predictors(df: pd.DataFrame, predictors: list[str]) -> pd.DataFrame:
    """Predictor matrix; binary predictors are derived from stored categorical columns."""
    out = {}
    for p in predictors:
        if p in DERIVED:
            col, yes = DERIVED[p]
            s = df[col].astype("string")
            out[p] = s.isin(yes).astype(float).where(s.notna())
        else:
            out[p] = pd.to_numeric(df[p], errors="coerce").astype(float)
    return pd.DataFrame(out, index=df.index)


@dataclass
class CoxRiskModel:
    """Fitted preprocessing (TRAIN medians / means / SDs) + lifelines CoxPHFitter."""

    predictors: list[str]
    medians: dict[str, float]
    means: dict[str, float]
    stds: dict[str, float]
    fitter: CoxPHFitter = field(repr=False)
    penalizer: float
    horizon_months: float

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        X = derive_predictors(df, self.predictors)
        for p in self.predictors:
            X[p] = (X[p].fillna(self.medians[p]) - self.means[p]) / self.stds[p]
        return X

    def risk_score(self, df: pd.DataFrame) -> np.ndarray:
        """Partial hazard (higher = higher risk); used for the C-index."""
        return np.asarray(self.fitter.predict_partial_hazard(self.transform(df)), dtype=float)

    def risk_at_horizon(self, df: pd.DataFrame, months: float | None = None) -> np.ndarray:
        """Predicted probability of cardiovascular death within ``months`` (default horizon)."""
        t = float(months if months is not None else self.horizon_months)
        surv = self.fitter.predict_survival_function(self.transform(df), times=[t])
        return 1.0 - np.asarray(surv.iloc[0], dtype=float)


def _prep_stats(X: pd.DataFrame) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    med = {c: float(X[c].median()) for c in X}
    filled = X.fillna(med)
    mean = {c: float(filled[c].mean()) for c in X}
    std = {c: float(filled[c].std(ddof=0)) or 1.0 for c in X}
    return med, mean, std


def fit_cox(
    df: pd.DataFrame,
    predictors: list[str],
    time: str,
    event: str,
    penalizer: float,
    l1_ratio: float,
    horizon: float,
) -> CoxRiskModel:
    X = derive_predictors(df, predictors)
    med, mean, std = _prep_stats(X)
    model = CoxRiskModel(predictors, med, mean, std, CoxPHFitter(), penalizer, horizon)
    data = model.transform(df)
    data[time] = df[time].astype(float).to_numpy()
    data[event] = df[event].astype(int).to_numpy()
    fitter = CoxPHFitter(penalizer=penalizer, l1_ratio=l1_ratio)
    fitter.fit(data, duration_col=time, event_col=event)
    model.fitter = fitter
    return model


def c_index(model: CoxRiskModel, df: pd.DataFrame, time: str, event: str) -> float:
    return float(
        concordance_index(df[time].astype(float), -model.risk_score(df), df[event].astype(int))
    )


def choose_penalizer(
    df: pd.DataFrame, cfg: dict[str, Any], seed: int
) -> tuple[float, dict[str, dict[str, float]]]:
    """Penalizer with the highest mean k-fold CV C-index on TRAIN (ties -> larger penalty)."""
    time, event = cfg["time"], cfg["event"]
    cv = StratifiedKFold(n_splits=int(cfg["cv_folds"]), shuffle=True, random_state=seed)
    scores: dict[str, dict[str, float]] = {}
    for pen in cfg["penalizer_grid"]:
        folds = []
        for fit_idx, ev_idx in cv.split(df, df[event].astype(int)):
            m = fit_cox(
                df.iloc[fit_idx],
                cfg["predictors"],
                time,
                event,
                float(pen),
                float(cfg["l1_ratio"]),
                float(cfg["horizon_months"]),
            )
            folds.append(c_index(m, df.iloc[ev_idx], time, event))
        scores[str(pen)] = {"mean": float(np.mean(folds)), "std": float(np.std(folds, ddof=1))}
    best = max(scores, key=lambda p: (round(scores[p]["mean"], 6), float(p)))
    return float(best), scores


def ph_test(model: CoxRiskModel, df: pd.DataFrame, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Schoenfeld-residual proportional-hazards test on TRAIN, one row per predictor."""
    data = model.transform(df)
    data[cfg["time"]] = df[cfg["time"]].astype(float).to_numpy()
    data[cfg["event"]] = df[cfg["event"]].astype(int).to_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = proportional_hazard_test(
            model.fitter, data, time_transform=cfg["ph_test"]["time_transform"]
        )
    alpha = float(cfg["ph_test"]["alpha"])
    out = []
    for name, row in res.summary.iterrows():
        var = name[0] if isinstance(name, tuple) else name
        p = float(row["p"])
        out.append(
            {
                "predictor": str(var),
                "test_statistic": float(row["test_statistic"]),
                "p": p,
                "violation": p < alpha,
            }
        )
    return out


def bootstrap_c_index(
    model: CoxRiskModel, df: pd.DataFrame, time: str, event: str, n: int, ci: float, seed: int
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    t = df[time].astype(float).to_numpy()
    e = df[event].astype(int).to_numpy()
    s = -model.risk_score(df)
    stats: list[float] = []
    while len(stats) < n:
        idx = rng.integers(0, len(t), len(t))
        if e[idx].sum() == 0:
            continue
        stats.append(concordance_index(t[idx], s[idx], e[idx]))
    a = (1 - ci) / 2
    return {
        "estimate": float(concordance_index(t, s, e)),
        "low": float(np.quantile(stats, a)),
        "high": float(np.quantile(stats, 1 - a)),
        "n": int(n),
    }


def horizon_calibration(
    model: CoxRiskModel, df: pd.DataFrame, cfg: dict[str, Any]
) -> dict[str, Any]:
    """Predicted vs Kaplan-Meier observed risk at the horizon, by predicted-risk groups."""
    time, event = cfg["time"], cfg["event"]
    h = float(cfg["horizon_months"])
    risk = model.risk_at_horizon(df, h)
    k = int(cfg["calibration_groups"])
    groups = pd.qcut(pd.Series(risk).rank(method="first"), k, labels=False).to_numpy()
    rows = []
    for g in range(k):
        m = groups == g
        sub = df.loc[m]
        km = KaplanMeierFitter().fit(sub[time].astype(float), sub[event].astype(int))
        observed = 1.0 - float(km.survival_function_at_times(h).iloc[0])
        rows.append(
            {
                "group": g + 1,
                "n": int(m.sum()),
                "events_total": int(sub[event].sum()),
                "events_by_horizon": int(((sub[event] == 1) & (sub[time] <= h)).sum()),
                "followed_to_horizon": int((sub[time] >= h).sum()),
                "mean_predicted": float(risk[m].mean()),
                "observed_km": observed,
            }
        )
    all_have_events = all(r["events_by_horizon"] > 0 for r in rows)
    return {"horizon_months": h, "groups": rows, "all_groups_have_events": all_have_events}


__all__ = [
    "CoxRiskModel",
    "bootstrap_c_index",
    "c_index",
    "choose_penalizer",
    "derive_predictors",
    "fit_cox",
    "horizon_calibration",
    "ph_test",
]
