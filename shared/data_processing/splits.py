"""Reproducible train/validation/test splits."""

from __future__ import annotations

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split


class SplitError(ValueError):
    """Raised when a split would violate an integrity rule."""


def stratified_holdout(
    df: pd.DataFrame, fraction: float, stratify_by: str, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split off ``fraction`` of rows, stratified by a binary label."""
    if df[stratify_by].isna().any():
        raise SplitError(f"cannot stratify: {stratify_by} has missing values")
    strat = df[stratify_by].astype(int)
    a, b = train_test_split(df, test_size=fraction, stratify=strat, random_state=seed, shuffle=True)
    return a.sort_index(), b.sort_index()


def cycle_split(
    df: pd.DataFrame,
    train_val_cycles: list[str],
    test_cycles: list[str],
    val_fraction: float,
    stratify_by: str,
    seed: int,
    cycle_col: str = "cycle",
) -> dict[str, pd.DataFrame]:
    """Test = whole held-out cycles; train/val = stratified split of the other cycles."""
    overlap = set(train_val_cycles) & set(test_cycles)
    if overlap:
        raise SplitError(f"cycles in both train/val and test: {sorted(overlap)}")
    test = df[df[cycle_col].isin(test_cycles)]
    dev = df[df[cycle_col].isin(train_val_cycles)]
    train, val = stratified_holdout(dev, val_fraction, stratify_by, seed)
    return {"train": train, "val": val, "test": test.sort_index()}


def stratified_three_way(
    df: pd.DataFrame, test_fraction: float, val_fraction: float, stratify_by: str, seed: int
) -> dict[str, pd.DataFrame]:
    """Stratified hold-out test, then a stratified validation split of the remainder."""
    dev, test = stratified_holdout(df, test_fraction, stratify_by, seed)
    train, val = stratified_holdout(dev, val_fraction, stratify_by, seed)
    return {"train": train, "val": val, "test": test}


def group_split(
    df: pd.DataFrame, group_col: str, train: float, val: float, test: float, seed: int
) -> dict[str, pd.DataFrame]:
    """Split by group (e.g. patient) so no group appears in more than one split.

    Fractions apply to groups; row shares can differ slightly.
    """
    if abs(train + val + test - 1.0) > 1e-9:
        raise SplitError("train + val + test must equal 1")
    groups = df[group_col]
    gss = GroupShuffleSplit(n_splits=1, test_size=val + test, random_state=seed)
    tr_idx, rest_idx = next(gss.split(df, groups=groups))
    rest = df.iloc[rest_idx]
    gss2 = GroupShuffleSplit(n_splits=1, test_size=test / (val + test), random_state=seed)
    va_idx, te_idx = next(gss2.split(rest, groups=rest[group_col]))
    out = {
        "train": df.iloc[tr_idx].sort_index(),
        "val": rest.iloc[va_idx].sort_index(),
        "test": rest.iloc[te_idx].sort_index(),
    }
    assert_no_group_overlap(out, group_col)
    return out


def assert_no_group_overlap(splits: dict[str, pd.DataFrame], group_col: str) -> None:
    names = list(splits)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            shared = set(splits[a][group_col]) & set(splits[b][group_col])
            if shared:
                raise SplitError(f"{len(shared)} {group_col} values in both {a} and {b}")
