"""Feature lists, forbidden-input enforcement and cross-cycle availability checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd


class LeakageError(ValueError):
    """Raised when a forbidden column would reach a feature list or feature matrix."""


@dataclass(frozen=True)
class FeatureSpec:
    numeric: list[str]
    categorical: list[str]
    forbidden_columns: list[str] = field(default_factory=list)
    forbidden_patterns: list[str] = field(default_factory=list)

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> FeatureSpec:
        feats = cfg["features"]
        forb = cfg.get("forbidden", {})
        return cls(
            list(feats.get("numeric", [])),
            list(feats.get("categorical", [])),
            list(forb.get("columns", [])),
            list(forb.get("patterns", [])),
        )

    @property
    def all(self) -> list[str]:
        return self.numeric + self.categorical

    def forbidden_in(self, columns: list[str] | pd.Index) -> list[str]:
        """Columns in ``columns`` that are forbidden by name or pattern."""
        bad = []
        for col in columns:
            if col in self.forbidden_columns or any(
                re.search(p, str(col)) for p in self.forbidden_patterns
            ):
                bad.append(str(col))
        return bad

    def check(self, columns: list[str] | pd.Index | None = None) -> None:
        """Raise :class:`LeakageError` if any feature (or given column) is forbidden."""
        cols = list(columns) if columns is not None else self.all
        bad = self.forbidden_in(cols)
        if bad:
            raise LeakageError(f"forbidden input column(s) in feature set: {bad}")
        dup = set(self.numeric) & set(self.categorical)
        if dup:
            raise LeakageError(f"columns listed as both numeric and categorical: {sorted(dup)}")

    def without(self, drop: list[str]) -> FeatureSpec:
        return FeatureSpec(
            [c for c in self.numeric if c not in drop],
            [c for c in self.categorical if c not in drop],
            self.forbidden_columns,
            self.forbidden_patterns,
        )


def make_feature_matrix(df: pd.DataFrame, spec: FeatureSpec) -> pd.DataFrame:
    """Select the feature columns; raise if a forbidden column is requested or missing."""
    spec.check()
    missing = [c for c in spec.all if c not in df.columns]
    if missing:
        raise KeyError(f"feature columns missing from data: {missing}")
    X = df[spec.all].copy()
    spec.check(X.columns)
    return X


def unavailable_by_cycle(
    df: pd.DataFrame, features: list[str], cycles: list[str], cycle_col: str = "cycle"
) -> dict[str, list[str]]:
    """Features that are absent or entirely missing in at least one cycle -> those cycles."""
    out: dict[str, list[str]] = {}
    for feat in features:
        bad = []
        for cyc in cycles:
            part = df.loc[df[cycle_col] == cyc]
            if feat not in df.columns or part.empty or part[feat].isna().all():
                bad.append(cyc)
        if bad:
            out[feat] = bad
    return out
