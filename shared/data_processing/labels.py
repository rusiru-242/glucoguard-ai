"""Build binary labels from config criteria and record which criterion triggered them."""

from __future__ import annotations

from typing import Any

import pandas as pd

from shared.data_processing.rules import evaluate, evaluate_all


def apply_label(df: pd.DataFrame, spec: dict[str, Any]) -> tuple[pd.Series, pd.Series]:
    """Return ``(label, criterion)`` for an "any criterion" label spec.

    - label = 1 if any criterion is met;
    - label = 0 if no criterion is met and every column in ``spec["requires"]`` is present;
    - otherwise missing (``<NA>``).

    Optional ``spec["population"]`` (a list of rules, all must hold) restricts the label to a
    subpopulation: rows outside it are missing whatever the criteria say.

    ``criterion`` names the triggered criteria joined with ``+`` (e.g. ``"hba1c+fpg"``),
    ``"none"`` for negatives and missing when the label is missing.
    """
    hits = pd.DataFrame({c["name"]: evaluate(df, c) for c in spec["criteria"]}, index=df.index)
    positive = hits.any(axis=1)
    requires = list(spec.get("requires", []))
    complete = df[requires].notna().all(axis=1) if requires else pd.Series(True, index=df.index)
    population = spec.get("population")
    if population:
        inside = evaluate_all(df, population)
        positive &= inside
        complete &= inside

    label = pd.Series(pd.NA, index=df.index, dtype="Int8")
    label[positive] = 1
    label[~positive & complete] = 0

    names = hits.apply(lambda r: "+".join(hits.columns[r.to_numpy()]), axis=1)
    criterion = pd.Series(pd.NA, index=df.index, dtype="string")
    criterion[positive] = names[positive]
    criterion[~positive & complete] = "none"
    return label, criterion
