"""Evaluate simple config rules such as ``{column: RIDAGEYR, op: ">=", value: 20}``."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

OPS = (">=", ">", "<=", "<", "==", "!=", "in", "not_in", "notna", "isna")


class RuleError(ValueError):
    """Raised for a malformed rule or a rule on a missing column."""


def evaluate(df: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    """Return a boolean mask (no missing values) for ``rule`` evaluated on ``df``.

    Comparisons on missing values are False, except ``!=`` / ``not_in``, which keep missing
    values (e.g. "not pregnant" keeps people with unknown pregnancy status).
    """
    column, op = rule.get("column"), rule.get("op")
    if op not in OPS:
        raise RuleError(f"unknown op {op!r} in rule {rule}")
    if column not in df.columns:
        raise RuleError(f"rule column {column!r} not in data")
    s = df[column]
    value: Any = rule.get("value")
    if op == "notna":
        mask = s.notna()
    elif op == "isna":
        mask = s.isna()
    elif op == "in":
        mask = s.isin(list(value))
    elif op == "not_in":
        mask = ~s.isin(list(value))
    elif op == "!=":
        mask = s.isna() | (s != value)
    else:
        num = pd.to_numeric(s, errors="coerce")
        cmp = {
            ">=": np.greater_equal,
            ">": np.greater,
            "<=": np.less_equal,
            "<": np.less,
            "==": np.equal,
        }[op]
        mask = pd.Series(cmp(num.to_numpy(dtype=float), float(value)), index=df.index)
        mask &= num.notna()
    return mask.astype(bool)


def evaluate_all(df: pd.DataFrame, rules: list[dict[str, Any]]) -> pd.Series:
    mask = pd.Series(True, index=df.index)
    for rule in rules:
        mask &= evaluate(df, rule)
    return mask
