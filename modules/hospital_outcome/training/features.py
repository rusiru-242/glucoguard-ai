"""Module C feature engineering on top of the Phase 03 cleaned table.

- ``build_model_preprocessor``: the shared Phase 03 preprocessor (median impute + indicators,
  "Missing" + one-hot, optional scaling) or, for CatBoost, a native-categorical variant that
  keeps categorical columns as strings (CatBoost encodes them itself).
- ``age_band``: "[70-80)" labels from ``age_ordinal`` (the source's 10-year bands).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer

from shared.data_processing.features import FeatureSpec
from shared.data_processing.pipelines import (
    MISSING_CATEGORY,
    _to_float,
    _to_object,
    build_preprocessor,
)

AGE_BANDS = [f"[{10 * k}-{10 * k + 10})" for k in range(10)]


def age_band(age_ordinal: pd.Series) -> pd.Series:
    """``7`` -> ``"[70-80)"``; missing stays missing."""
    codes = pd.to_numeric(age_ordinal, errors="coerce")
    return codes.map(lambda k: AGE_BANDS[int(k)] if pd.notna(k) else pd.NA).astype("string")


def age_band_to_ordinal(band: str) -> int:
    """``"[70-80)"`` or ``"70-80"`` -> ``7``."""
    s = band.strip().lstrip("[").split("-")[0]
    value = int(s) // 10
    if not 0 <= value <= 9 or AGE_BANDS[value].strip("[)") != band.strip().strip("[)"):
        raise ValueError(f"age band must be one of {AGE_BANDS}, got {band!r}")
    return value


def catboost_preprocessor(spec_cfg: dict[str, Any]) -> ColumnTransformer:
    """Numeric -> float (NaN kept; CatBoost handles it); categorical -> str with "Missing"."""
    spec = FeatureSpec.from_config(spec_cfg)
    spec.check()
    cat = Pipeline(
        [
            ("to_object", FunctionTransformer(_to_object, feature_names_out="one-to-one")),
            ("impute", SimpleImputer(strategy="constant", fill_value=MISSING_CATEGORY)),
            ("to_str", FunctionTransformer(_to_str, feature_names_out="one-to-one")),
        ]
    )
    num = FunctionTransformer(_to_float, feature_names_out="one-to-one")
    ct = ColumnTransformer(
        [("num", num, spec.numeric), ("cat", cat, spec.categorical)],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    ct.set_output(transform="pandas")
    return ct


def _to_str(X: Any) -> Any:
    if isinstance(X, pd.DataFrame):
        return X.astype(str)
    return np.asarray(X).astype(str)


def build_model_preprocessor(kind: str, spec_cfg: dict[str, Any]) -> ColumnTransformer:
    if kind == "shared":
        return build_preprocessor(spec_cfg, scale=False)
    if kind == "shared_scaled":
        return build_preprocessor(spec_cfg, scale=True)
    if kind == "catboost_native":
        return catboost_preprocessor(spec_cfg)
    raise ValueError(f"unknown preprocessing {kind!r}")


def subgroup_values(frame: pd.DataFrame, variable: str) -> pd.Series:
    if variable == "age_band":
        return age_band(frame["age_ordinal"]).fillna("Missing")
    return frame[variable].astype("string").fillna("Missing")


__all__ = [
    "AGE_BANDS",
    "age_band",
    "age_band_to_ordinal",
    "build_model_preprocessor",
    "catboost_preprocessor",
    "subgroup_values",
]
