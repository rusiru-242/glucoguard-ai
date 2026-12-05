"""Global explanations on VALIDATION: mean |SHAP| ranking and its sanity checks.

- mean |SHAP| per original feature (the ranking shown in the report and UI);
- permutation importance on VALIDATION: drop in ROC-AUC of the base model when one original
  feature column is shuffled (seeded, ``n_repeats`` shuffles);
- logistic regression only: standardised coefficients, |coef x SD of the transformed column|
  summed per original feature (numeric columns are already standardised by the pipeline);
- Spearman rank correlation between the rankings, top-5 overlap and the features whose ranks
  differ by a lot, with data-driven context (correlated or derived partner features, share
  missing);
- subgroup view: mean |SHAP| ranking inside the Phase 07 flagged subgroups.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from shared.explainability.explainer import Explanation, ModelExplainer


def ranks(scores: dict[str, float]) -> dict[str, int]:
    """1 = most important; ties broken by feature order (stable)."""
    order = sorted(scores, key=lambda f: -scores[f])
    return {f: i + 1 for i, f in enumerate(order)}


def mean_abs_shap(expl: Explanation) -> dict[str, float]:
    return {
        f: float(v)
        for f, v in zip(expl.features, np.abs(expl.shap_values).mean(axis=0), strict=True)
    }


def mean_shap(expl: Explanation) -> dict[str, float]:
    return {f: float(v) for f, v in zip(expl.features, expl.shap_values.mean(axis=0), strict=True)}


def permutation_importance(
    base_predict: Any,
    X: pd.DataFrame,
    y: np.ndarray,
    features: list[str],
    n_repeats: int,
    seed: int,
) -> tuple[float, dict[str, dict[str, float]]]:
    """``(baseline ROC-AUC, {feature: {mean, std}})``: ROC-AUC drop when a column is shuffled."""
    rng = np.random.default_rng(seed)
    base = float(roc_auc_score(y, base_predict(X)))
    out: dict[str, dict[str, float]] = {}
    for f in features:
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            Xp[f] = X[f].to_numpy()[rng.permutation(len(X))]
            drops.append(base - float(roc_auc_score(y, base_predict(Xp))))
        out[f] = {"mean": float(np.mean(drops)), "std": float(np.std(drops, ddof=1))}
    return base, out


def standardised_coefficients(
    explainer: ModelExplainer, X: pd.DataFrame
) -> dict[str, float] | None:
    """|coef x SD(transformed column)| summed per original feature; None for non-linear models."""
    if not isinstance(explainer.clf, LogisticRegression):
        return None
    Xt = explainer.transform(X)
    contrib = np.abs(explainer.clf.coef_.ravel() * Xt.std(axis=0, ddof=1))
    agg = contrib @ explainer.agg
    return {f: float(v) for f, v in zip(explainer.features, agg, strict=True)}


def rank_agreement(a: dict[str, float], b: dict[str, float]) -> dict[str, Any]:
    feats = list(a)
    rho = spearmanr([a[f] for f in feats], [b[f] for f in feats]).statistic
    ra, rb = ranks(a), ranks(b)
    top_a = {f for f in feats if ra[f] <= 5}
    top_b = {f for f in feats if rb[f] <= 5}
    return {
        "spearman": None if rho is None or np.isnan(rho) else float(rho),
        "top5_overlap": len(top_a & top_b),
        "n_features": len(feats),
    }


def related_features(
    X: pd.DataFrame, numeric: list[str], derived: dict[str, list[str]], threshold: float = 0.7
) -> dict[str, dict[str, str]]:
    """Per feature: ``{other feature: note}`` for numeric features with |Spearman r| >=
    ``threshold`` on VALIDATION, and features it is derived from (or derived into) by the
    Phase 03 definitions."""
    out: dict[str, dict[str, list[str]]] = {f: {} for f in X.columns}
    num = [c for c in numeric if c in X.columns]
    if len(num) > 1:
        corr = X[num].astype(float).corr(method="spearman")
        for f in num:
            for g in num:
                r = corr.loc[f, g]
                if f != g and pd.notna(r) and abs(r) >= threshold:
                    out[f].setdefault(g, []).append(f"r = {r:.2f}")
    for f, sources in derived.items():
        for g in sources:
            if f in out and g in X.columns:
                out[f].setdefault(g, []).insert(0, "derived")
                out[g].setdefault(f, []).insert(0, "derived")
    return {f: {g: "; ".join(n) for g, n in d.items()} for f, d in out.items()}


def disagreements(
    shap_rank: dict[str, int],
    other_rank: dict[str, int],
    other_name: str,
    gap: int,
    top: int,
    related: dict[str, dict[str, str]],
    missing_share: dict[str, float],
    permutation: dict[str, dict[str, float]] | None = None,
) -> list[dict[str, Any]]:
    """Features in either top-``top`` whose ranks differ by >= ``gap``, with context."""
    out = []
    for f in shap_rank:
        d = other_rank[f] - shap_rank[f]
        if (shap_rank[f] <= top or other_rank[f] <= top) and abs(d) >= gap:
            out.append(
                {
                    "feature": f,
                    "shap_rank": shap_rank[f],
                    f"{other_name}_rank": other_rank[f],
                    "related": related.get(f, {}),
                    "missing_share": round(missing_share.get(f, 0.0), 4),
                    "permutation_within_noise": (
                        None
                        if permutation is None
                        else abs(permutation[f]["mean"]) < 2 * permutation[f]["std"]
                    ),
                }
            )
    return sorted(out, key=lambda r: r["shap_rank"])


@dataclass
class Subgroup:
    key: str
    label: str
    mask: np.ndarray
    flagged_phase07: bool


def subgroup_view(
    expl: Explanation, groups: list[Subgroup], overall: dict[str, float], top: int = 5
) -> list[dict[str, Any]]:
    overall_rank = ranks(overall)
    out = []
    for g in groups:
        n = int(g.mask.sum())
        if n == 0:
            continue
        m = np.abs(expl.shap_values[g.mask]).mean(axis=0)
        scores = {f: float(v) for f, v in zip(expl.features, m, strict=True)}
        r = ranks(scores)
        out.append(
            {
                "key": g.key,
                "label": g.label,
                "n": n,
                "flagged_phase07": g.flagged_phase07,
                "top": [
                    {
                        "feature": f,
                        "mean_abs_shap": scores[f],
                        "rank": r[f],
                        "overall_rank": overall_rank[f],
                    }
                    for f in sorted(scores, key=lambda k: -scores[k])[:top]
                ],
            }
        )
    return out


__all__ = [
    "Subgroup",
    "disagreements",
    "mean_abs_shap",
    "mean_shap",
    "permutation_importance",
    "rank_agreement",
    "ranks",
    "related_features",
    "standardised_coefficients",
    "subgroup_view",
]
