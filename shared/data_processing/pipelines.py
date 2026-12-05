"""Leakage-safe sklearn preprocessing, fitted on the training split only.

numeric     -> to float -> impute (median) + missing indicators -> optional StandardScaler
categorical -> to object -> impute (constant "Missing" or most frequent) -> one-hot
               (handle_unknown="ignore")
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from shared.data_processing.features import FeatureSpec, make_feature_matrix

MISSING_CATEGORY = "Missing"


def _to_float(X: pd.DataFrame) -> pd.DataFrame:
    return X.apply(pd.to_numeric, errors="coerce").astype(float)


def _to_object(X: pd.DataFrame) -> pd.DataFrame:
    obj = X.astype(object)
    return obj.where(X.notna(), np.nan)


def build_preprocessor(
    module_config: dict[str, Any], scale: bool | None = None
) -> ColumnTransformer:
    """ColumnTransformer for the config's features. Raises LeakageError on forbidden inputs."""
    spec = FeatureSpec.from_config(module_config)
    spec.check()
    prep = module_config.get("preprocessing", {})
    if scale is None:
        scale = bool(prep.get("scale_numeric", False))

    num_steps: list[tuple[str, Any]] = [
        ("to_float", FunctionTransformer(_to_float, feature_names_out="one-to-one")),
        (
            "impute",
            SimpleImputer(
                strategy=prep.get("numeric_impute", "median"),
                add_indicator=True,
                keep_empty_features=True,
            ),
        ),
    ]
    if scale:
        num_steps.append(("scale", StandardScaler()))

    cat_strategy = prep.get("categorical_impute", "constant")
    cat_steps: list[tuple[str, Any]] = [
        ("to_object", FunctionTransformer(_to_object, feature_names_out="one-to-one")),
        ("impute", SimpleImputer(strategy=cat_strategy, fill_value=MISSING_CATEGORY)),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ]
    transformers = []
    if spec.numeric:
        transformers.append(("num", Pipeline(num_steps), spec.numeric))
    if spec.categorical:
        transformers.append(("cat", Pipeline(cat_steps), spec.categorical))
    return ColumnTransformer(transformers, remainder="drop", verbose_feature_names_out=True)


def fit_transform_splits(
    module_config: dict[str, Any],
    train: pd.DataFrame,
    others: dict[str, pd.DataFrame] | None = None,
    save_path: Path | None = None,
    scale: bool | None = None,
) -> tuple[ColumnTransformer, dict[str, pd.DataFrame]]:
    """Fit on ``train`` only, transform train and ``others`` (e.g. val/test); optionally save."""
    spec = FeatureSpec.from_config(module_config)
    pre = build_preprocessor(module_config, scale=scale)
    pre.set_output(transform="pandas")
    out = {"train": pre.fit_transform(make_feature_matrix(train, spec))}
    for name, df in (others or {}).items():
        out[name] = pre.transform(make_feature_matrix(df, spec))
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pre, save_path)
    return pre, out
