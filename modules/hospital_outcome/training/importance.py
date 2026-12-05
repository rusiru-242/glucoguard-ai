"""Model-native feature importance (a preview; SHAP explanations come in Phase 08).

- logistic regression: |coefficient| (numeric features standardised, categories one-hot);
- random forest / LightGBM / XGBoost: the library's ``feature_importances_`` (split/gain based);
- CatBoost: ``get_feature_importance()`` (PredictionValuesChange).

Expanded columns (one-hot levels, missing indicators) are mapped back to their source feature;
per feature the importances are summed (trees) or the largest |coefficient| is taken (LR).
These are associations inside the model, not causal effects.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.pipeline import Pipeline


def _clean_name(name: str) -> str:
    for prefix in ("num__", "cat__"):
        if name.startswith(prefix):
            name = name[len(prefix) :]
    return name.removeprefix("missingindicator_")


def source_feature(name: str, features: list[str]) -> str:
    """Original feature of an expanded column (longest matching feature name)."""
    clean = _clean_name(name)
    matches = [f for f in features if clean == f or clean.startswith(f + "_")]
    return max(matches, key=len) if matches else clean


def feature_importance(pipeline: Pipeline, features: list[str], top: int = 20) -> dict[str, Any]:
    prep, clf = pipeline.named_steps["prep"], pipeline.named_steps["clf"]
    names = [str(n) for n in prep.get_feature_names_out()]
    if hasattr(clf, "coef_"):
        values = np.abs(np.asarray(clf.coef_, dtype=float).ravel())
        kind, agg = "|coefficient|", "max"
    else:
        values = np.asarray(clf.feature_importances_, dtype=float)
        kind, agg = "native importance", "sum"
    if len(values) != len(names):  # pragma: no cover - defensive
        raise ValueError("importance length does not match the preprocessed feature names")
    by_feature: dict[str, float] = {}
    for n, v in zip(names, values, strict=True):
        f = source_feature(n, features)
        by_feature[f] = max(by_feature.get(f, 0.0), v) if agg == "max" else by_feature.get(f, 0) + v
    total = sum(by_feature.values()) or 1.0
    features_sorted = sorted(by_feature.items(), key=lambda kv: -kv[1])
    columns_sorted = sorted(zip(names, values, strict=True), key=lambda kv: -kv[1])[:top]
    return {
        "kind": kind,
        "aggregation": agg,
        "by_feature": [
            {"feature": f, "importance": float(v), "share": float(v / total)}
            for f, v in features_sorted
        ],
        "top_columns": [
            {"column": _clean_name(n), "importance": float(v)} for n, v in columns_sorted
        ],
    }


__all__ = ["feature_importance", "source_feature"]
