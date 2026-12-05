"""Gradient boosting (LightGBM / XGBoost / CatBoost) with early stopping on an inner
PATIENT-GROUPED split of the data it is fitted on.

``fit(X, y, groups)`` receives ``patient_nbr`` through scikit-learn metadata routing (only the
rows of the current training fold). The early-stopping rows are whole patients of that fold,
never the CV hold-out fold or the validation split. Without ``groups`` (e.g. a quick refit) the
inner split is stratified by row.

Early stopping monitors AUC, not log-loss: with class weights (``scale_pos_weight``) the
predicted probabilities are deliberately shifted, so unweighted log-loss on the early-stopping
rows worsens from the first trees and stops training almost immediately.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.model_selection import StratifiedGroupKFold, train_test_split


def inner_split(
    y: np.ndarray, groups: np.ndarray | None, fraction: float, seed: int
) -> tuple[np.ndarray, np.ndarray]:
    """``(fit_idx, early_stopping_idx)``; patient-grouped and stratified when groups are given."""
    idx = np.arange(len(y))
    if groups is None:
        a, b = train_test_split(idx, test_size=fraction, stratify=y, random_state=seed)
        return np.sort(a), np.sort(b)
    k = max(2, int(round(1 / fraction)))
    cv = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=seed)
    fit_idx, es_idx = next(cv.split(idx.reshape(-1, 1), y, groups))
    return fit_idx, es_idx


def _rows(X: Any, idx: np.ndarray) -> Any:
    return X.iloc[idx] if isinstance(X, pd.DataFrame) else np.asarray(X)[idx]


class GroupedEarlyStoppedGBM(ClassifierMixin, BaseEstimator):
    """Conservative boosted trees with inner grouped early stopping and class balancing.

    ``balance_classes`` sets ``scale_pos_weight`` = negatives / positives of the fit rows.
    Library-specific parameters are ignored by the others (``num_leaves`` /
    ``min_child_samples``: LightGBM; ``min_child_weight``: XGBoost). For CatBoost, ``max_depth``
    is ``depth``, ``reg_lambda`` is ``l2_leaf_reg``, and string/object columns are categorical.
    """

    def __init__(
        self,
        library: str = "lightgbm",
        n_estimators: int = 2000,
        learning_rate: float = 0.05,
        max_depth: int = 4,
        num_leaves: int = 15,
        min_child_samples: int = 100,
        min_child_weight: float = 10.0,
        subsample: float = 0.8,
        colsample_bytree: float = 0.8,
        reg_lambda: float = 5.0,
        early_stopping_rounds: int = 50,
        validation_fraction: float = 0.15,
        balance_classes: bool = True,
        random_state: int = 0,
        n_jobs: int = 1,
    ) -> None:
        self.library = library
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.num_leaves = num_leaves
        self.min_child_samples = min_child_samples
        self.min_child_weight = min_child_weight
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.reg_lambda = reg_lambda
        self.early_stopping_rounds = early_stopping_rounds
        self.validation_fraction = validation_fraction
        self.balance_classes = balance_classes
        self.random_state = random_state
        self.n_jobs = n_jobs

    def _model(self, spw: float, cat_features: list[str]) -> Any:
        if self.library == "catboost":
            from catboost import CatBoostClassifier

            return CatBoostClassifier(
                iterations=self.n_estimators,
                learning_rate=self.learning_rate,
                depth=self.max_depth,
                l2_leaf_reg=self.reg_lambda,
                scale_pos_weight=spw,
                random_seed=self.random_state,
                thread_count=self.n_jobs,
                cat_features=cat_features or None,
                eval_metric="AUC",
                early_stopping_rounds=self.early_stopping_rounds,
                use_best_model=True,
                verbose=False,
                allow_writing_files=False,
            )
        common: dict[str, Any] = {
            "n_estimators": self.n_estimators,
            "learning_rate": self.learning_rate,
            "max_depth": self.max_depth,
            "subsample": self.subsample,
            "colsample_bytree": self.colsample_bytree,
            "reg_lambda": self.reg_lambda,
            "random_state": self.random_state,
            "n_jobs": self.n_jobs,
            "scale_pos_weight": spw,
        }
        if self.library == "lightgbm":
            from lightgbm import LGBMClassifier

            return LGBMClassifier(
                **common,
                num_leaves=self.num_leaves,
                min_child_samples=self.min_child_samples,
                subsample_freq=1,
                deterministic=True,
                force_row_wise=True,
                metric="auc",
                verbose=-1,
            )
        if self.library == "xgboost":
            from xgboost import XGBClassifier

            return XGBClassifier(
                **common,
                min_child_weight=self.min_child_weight,
                tree_method="hist",
                eval_metric="auc",
                early_stopping_rounds=self.early_stopping_rounds,
            )
        raise ValueError(f"unknown library {self.library!r}")

    def fit(self, X: Any, y: Any, groups: Any = None) -> GroupedEarlyStoppedGBM:
        y = np.asarray(y).astype(int)
        g = None if groups is None else np.asarray(groups)
        fit_idx, es_idx = inner_split(y, g, self.validation_fraction, self.random_state)
        X_fit, X_es = _rows(X, fit_idx), _rows(X, es_idx)
        y_fit, y_es = y[fit_idx], y[es_idx]
        pos = max(int(y_fit.sum()), 1)
        spw = float((len(y_fit) - pos) / pos) if self.balance_classes else 1.0
        cats: list[str] = []
        if isinstance(X, pd.DataFrame):
            cats = [c for c in X.columns if not pd.api.types.is_numeric_dtype(X[c])]
        model = self._model(spw, cats)
        if self.library == "lightgbm":
            from lightgbm import early_stopping

            model.fit(
                X_fit,
                y_fit,
                eval_X=(X_es,),
                eval_y=(y_es,),
                callbacks=[early_stopping(self.early_stopping_rounds, verbose=False)],
            )
            self.best_iteration_ = int(model.best_iteration_ or self.n_estimators)
        elif self.library == "xgboost":
            model.fit(X_fit, y_fit, eval_set=[(X_es, y_es)], verbose=False)
            self.best_iteration_ = int(model.best_iteration) + 1
        else:
            model.fit(X_fit, y_fit, eval_set=(X_es, y_es))
            self.best_iteration_ = int(model.get_best_iteration()) + 1
        self.model_ = model
        self.inner_split_ = {"fit_rows": len(fit_idx), "early_stopping_rows": len(es_idx)}
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = int(np.asarray(X).shape[1])
        if isinstance(X, pd.DataFrame):
            self.feature_names_in_ = np.asarray(X.columns, dtype=object)
        return self

    def predict_proba(self, X: Any) -> np.ndarray:
        return np.asarray(self.model_.predict_proba(X), dtype=float)

    def predict(self, X: Any) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)

    @property
    def feature_importances_(self) -> np.ndarray:
        if self.library == "catboost":
            return np.asarray(self.model_.get_feature_importance(), dtype=float)
        return np.asarray(self.model_.feature_importances_, dtype=float)


__all__ = ["GroupedEarlyStoppedGBM", "inner_split"]
