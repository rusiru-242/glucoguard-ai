"""Gradient boosting with early stopping on an inner split of the data it is fitted on.

Inside cross-validation, ``fit`` only ever receives the training fold, so the early-stopping
validation rows come from that fold, never from the CV hold-out fold or the validation split.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.model_selection import train_test_split


class EarlyStoppedGBM(ClassifierMixin, BaseEstimator):
    """LightGBM or XGBoost classifier with conservative defaults and inner early stopping.

    Parameters that do not apply to the chosen library are ignored (``num_leaves`` and
    ``min_child_samples`` are LightGBM-only; ``min_child_weight`` is XGBoost-only).
    ``balance_classes`` sets ``scale_pos_weight`` = negatives / positives of the fit data.
    """

    def __init__(
        self,
        library: str = "lightgbm",
        n_estimators: int = 1000,
        learning_rate: float = 0.05,
        max_depth: int = 3,
        num_leaves: int = 7,
        min_child_samples: int = 50,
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

    def _model(self, spw: float) -> Any:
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
                verbose=-1,
            )
        if self.library == "xgboost":
            from xgboost import XGBClassifier

            return XGBClassifier(
                **common,
                min_child_weight=self.min_child_weight,
                tree_method="hist",
                eval_metric="logloss",
                early_stopping_rounds=self.early_stopping_rounds,
            )
        raise ValueError(f"unknown library {self.library!r}")

    def fit(self, X: Any, y: Any) -> EarlyStoppedGBM:
        y = np.asarray(y).astype(int)
        X_fit, X_es, y_fit, y_es = train_test_split(
            X,
            y,
            test_size=self.validation_fraction,
            stratify=y,
            random_state=self.random_state,
        )
        pos = max(int(y_fit.sum()), 1)
        spw = float((len(y_fit) - pos) / pos) if self.balance_classes else 1.0
        model = self._model(spw)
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
        else:
            model.fit(X_fit, y_fit, eval_set=[(X_es, y_es)], verbose=False)
            self.best_iteration_ = int(model.best_iteration) + 1
        self.model_ = model
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = int(np.asarray(X).shape[1])
        return self

    def predict_proba(self, X: Any) -> np.ndarray:
        return np.asarray(self.model_.predict_proba(X), dtype=float)

    def predict(self, X: Any) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


__all__ = ["EarlyStoppedGBM"]
