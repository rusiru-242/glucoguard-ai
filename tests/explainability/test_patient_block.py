"""Patient block: not-provided values, grouped display items and UI-safe fields (synthetic LR)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from shared.explainability.display import FeatureDisplay
from shared.explainability.explainer import ModelExplainer
from shared.explainability.patient import compact_top, display_items, patient_explanation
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


GROUPED = {**CFG, "groups": {"size_bp": {"name": "Size and pressure", "members": ["bmi", "sbp"]}}}


def test_grouped_items_add_up_to_ungrouped(setup: Any) -> None:
    ex, Xva = setup
    rows = Xva.dropna().iloc[:20]
    e = ex.explain(rows)
    for i in range(len(rows)):
        plain = patient_explanation(e, i, FeatureDisplay(CFG), "m", "v1", "label", 3, 100)
        grouped = patient_explanation(e, i, FeatureDisplay(GROUPED), "m", "v1", "label", 3, 100)
        check_block(grouped)
        assert [d["contribution"] for d in grouped["details"]] == [
            d["contribution"] for d in plain["details"]
        ]
        raw = {d["feature"]: d["contribution"] for d in plain["details"]}
        steps = {s["feature"]: s["contribution"] for s in grouped["waterfall"]["steps"]}
        assert steps["size_bp"] == pytest.approx(raw["bmi"] + raw["sbp"], abs=1e-6)
        assert "bmi" not in steps and "sbp" not in steps
        total = sum(s["contribution"] for s in grouped["waterfall"]["steps"])
        assert total == pytest.approx(sum(raw.values()), abs=1e-5)
        assert grouped["model_output"] == plain["model_output"]


def test_group_phrase_lists_members_and_skips_missing(setup: Any) -> None:
    ex, Xva = setup
    row = Xva.dropna().iloc[[0]].copy()
    row["bmi"] = np.nan
    block = _block(ex, row, GROUPED)
    check_block(block)
    raw = {d["feature"]: d for d in block["details"]}
    assert raw["bmi"]["group"] == "size_bp" and raw["bmi"]["not_provided"]
    step = next(s for s in block["waterfall"]["steps"] if s["feature"] == "size_bp")
    assert step["contribution"] == pytest.approx(raw["sbp"]["contribution"], abs=1e-6)
    full_row = Xva.dropna().iloc[0]
    full = _block(ex, Xva.dropna().iloc[[0]], GROUPED)
    items = display_items(full["details"], full_row, FeatureDisplay(GROUPED))
    item = next(i for i in items if i["feature"] == "size_bp")
    assert item["kind"] == "group" and [m["feature"] for m in item["members"]] == ["bmi", "sbp"]
    assert item["phrase"].startswith("size and pressure (BMI ")
    assert "systolic blood pressure " in item["phrase"]


@pytest.mark.parametrize(
    "groups, match",
    [
        ({"g": {"name": "G", "members": ["ghost"]}}, "not a feature"),
        (
            {"g": {"name": "G", "members": ["bmi"]}, "h": {"name": "H", "members": ["bmi"]}},
            "is in groups",
        ),
        ({"g": {"name": "G", "members": []}}, "needs a name and members"),
        ({"g": {"name": "G", "members": ["bmi"], "labels": {"sbp": "x"}}}, "non-members"),
    ],
)
def test_bad_group_config_is_rejected(groups: dict, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        FeatureDisplay({**CFG, "groups": groups})


def test_project_groups_match_model_features() -> None:
    d = FeatureDisplay.load()
    assert set(d.groups) == {
        "age",
        "blood_pressure",
        "body_size",
        "alcohol_use",
        "prior_hospital_use",
    }
    assert d.group_of["RIDAGEYR"] == d.group_of["age_group"] == "age"
    # an empty member label shows the value alone: "age (52 years, age group 40-59)"
    assert d.member_text("RIDAGEYR", 52.0) == "52 years"
    assert d.member_text("age_group", "40-59") == "age group 40-59"
    assert d.group_of["sbp_mean"] == "blood_pressure"
    assert d.group_of["number_inpatient"] == "prior_hospital_use"
    assert d.member_text("sbp_mean", 142.0) == "systolic 142 mmHg"
    assert d.member_text("number_inpatient", 1.0) == "inpatient 1 admission"
    assert d.member_text("BMXBMI", 30.04) == "BMI 30.0 kg/m²"
    assert d.member_text("told_high_bp", 1.0) == "told of high blood pressure: yes"


def test_share_and_direction_are_ui_safe(setup: Any) -> None:
    ex, Xva = setup
    row = Xva.dropna().iloc[[0]].copy()
    row["smoking"] = None
    block = _block(ex, row, GROUPED)
    check_block(block)
    items = block["top_increasing"] + block["top_decreasing"]
    denom = sum(abs(s["contribution"]) for s in block["waterfall"]["steps"] if s["feature"])
    denom += sum(abs(d["contribution"]) for d in block["details"] if d["not_provided"])
    for i in items:
        assert i["share"] == pytest.approx(100 * abs(i["contribution"]) / denom, abs=0.051)
        assert i["direction"] == ("higher" if i["contribution"] > 0 else "lower")
    assert block["not_provided"]["direction"] in {"higher", "lower"}
    line = compact_top(block, "top_increasing")
    first = block["top_increasing"][0]
    assert line.startswith(f"{first['name']} ({first['value_display']}) [higher, ")
    assert str(first["contribution"]) not in line
