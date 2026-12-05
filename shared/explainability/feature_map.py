"""Map the preprocessor's output columns back to the original model features.

One-hot columns (``cat__RIDRETH3_nh_black``) and missing-indicator columns
(``num__missingindicator_INDFMPIR``) belong to the feature they were made from, so SHAP values
are summed per original feature. SHAP values are additive, so the sum is the feature's total
contribution.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

INDICATOR = "missingindicator_"


def _last(step: Any) -> Any:
    return step.steps[-1][1] if isinstance(step, Pipeline) else step


def column_owners(pre: ColumnTransformer) -> list[str]:
    """Original feature for every output column of a fitted ColumnTransformer, in order."""
    owners: list[str] = []
    for name, trans, cols in pre.transformers_:
        if name == "remainder" or trans == "drop" or len(cols) == 0:
            continue
        cols = list(cols)
        if trans == "passthrough":
            owners += cols
            continue
        last = _last(trans)
        if isinstance(last, OneHotEncoder):
            if last.drop_idx_ is not None:  # pragma: no cover - the project never drops
                raise NotImplementedError("OneHotEncoder(drop=...) is not supported")
            for col, cats in zip(cols, last.categories_, strict=True):
                owners += [col] * len(cats)
            continue
        for out in trans.get_feature_names_out(cols):
            out = str(out)
            owners.append(out[len(INDICATOR) :] if out.startswith(INDICATOR) else out)
    n_out = len(pre.get_feature_names_out())
    if len(owners) != n_out:
        raise ValueError(f"feature map has {len(owners)} columns, preprocessor outputs {n_out}")
    return owners


def aggregation_matrix(owners: list[str], features: list[str]) -> np.ndarray:
    """(n_columns, n_features) 0/1 matrix; ``shap @ M`` sums columns per original feature."""
    unknown = sorted(set(owners) - set(features))
    if unknown:
        raise ValueError(f"preprocessor columns from unknown features: {unknown}")
    index = {f: j for j, f in enumerate(features)}
    m = np.zeros((len(owners), len(features)))
    for i, owner in enumerate(owners):
        m[i, index[owner]] = 1.0
    return m


__all__ = ["aggregation_matrix", "column_owners"]
