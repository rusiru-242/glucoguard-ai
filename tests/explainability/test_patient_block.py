"""Patient block: not-provided values, grouped display items and UI-safe fields (synthetic LR)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from shared.explainability.display import FeatureDisplay
from shared.explainability.explainer import ModelExplainer
from shared.explainability.patient import patient_explanation
from shared.explainability.text import MISSING_NOTE
from tests.explainability.checks import check_block
from tests.explainability.test_explainer import FEATURES, _data, _fit

CFG: dict[str, Any] = {
    "missing_note_min_share": 0.05,
    "outcomes": {"label": "of something"},
    "features": {
        "age": {"name": "Age", "kind": "numeric", "unit": "years", "decimals": 0,
                "phrase": "age of {value}"},
        "bmi": {"name": "BMI", "kind": "numeric", "unit": "kg/m²", "decimals": 1,
                "phrase": "a BMI of {value}"},
        "sbp": {"name": "Systolic blood pressure", "kind": "numeric", "unit": "mmHg",
                "decimals": 0, "phrase": "systolic blood pressure of {value}"},
        "race": {"name": "Race", "kind": "categorical", "values": {"a": "group a",
                 "b": "group b", "c": "group c"}},
        "smoking": {"name": "Smoking", "kind": "categorical",
                    "values": {"never": "never smoking", "former": "former smoking",
                               "current": "current smoking"}},
    },
}  # fmt: skip


@pytest.fixture(scope="module")
def setup() -> tuple[ModelExplainer, pd.DataFrame]:
    (Xtr, ytr), (Xva, _) = _data(600, 1), _data(200, 2)
    ex = ModelExplainer(_fit("lr", Xtr, ytr), FEATURES, Xtr.iloc[:100], n_jobs=1)
    return ex, Xva


def _block(ex: ModelExplainer, X: pd.DataFrame, cfg: dict[str, Any] = CFG) -> dict[str, Any]:
    e = ex.explain(X)
    return patient_explanation(e, 0, FeatureDisplay(cfg), "m", "v1", "label", 3, 100)


def test_not_provided_values_are_kept_out_of_lists_and_text(setup: Any) -> None:
    ex, Xva = setup
    row = Xva.iloc[[0]].copy()
    row["bmi"] = np.nan
    row["smoking"] = None
    block = _block(ex, row)
    check_block(block)
    shown = {i["feature"] for i in block["top_increasing"] + block["top_decreasing"]}
    assert not {"bmi", "smoking"} & shown
    assert "not provided" not in block["text"].split(MISSING_NOTE)[0]
    assert set(block["not_provided"]["features"]) == {"BMI", "Smoking"}
    raw = {d["feature"]: d for d in block["details"]}
    assert raw["bmi"]["not_provided"] and raw["smoking"]["not_provided"]
    assert raw["bmi"]["contribution"] != 0  # kept for research use
    total = raw["bmi"]["contribution"] + raw["smoking"]["contribution"]
    assert block["not_provided"]["contribution"] == pytest.approx(total, abs=1e-6)
    steps = block["waterfall"]["steps"]
    assert steps[-1]["name"] == "Values not provided"


def test_missing_note_follows_threshold(setup: Any) -> None:
    ex, Xva = setup
    row = Xva.iloc[[0]].copy()
    row["bmi"] = np.nan
    always = _block(ex, row, {**CFG, "missing_note_min_share": 0.0})
    never = _block(ex, row, {**CFG, "missing_note_min_share": 1.01})
    assert MISSING_NOTE in always["text"] and MISSING_NOTE in always["notes"]
    assert MISSING_NOTE not in never["text"] and MISSING_NOTE not in never["notes"]
    complete = _block(ex, Xva.dropna().iloc[[0]], {**CFG, "missing_note_min_share": 0.0})
    assert complete["not_provided"]["features"] == []
    assert MISSING_NOTE not in complete["text"]


def test_missing_category_counts_as_not_provided() -> None:
    d = FeatureDisplay(CFG)
    assert d.not_provided("smoking", "Missing") and d.not_provided("bmi", None)
    assert not d.not_provided("smoking", "never") and not d.not_provided("bmi", 0.0)
