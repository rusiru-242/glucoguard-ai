"""Plain-language formatter and configs/feature_display.yaml."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from shared.explainability.display import FeatureDisplay
from shared.explainability.text import (
    BANNED,
    ENDING,
    BannedWordError,
    check_text,
    format_explanation,
)
from shared.utilities.config import load_config
from shared.utilities.paths import get_project_root

ROOT = get_project_root()


@pytest.fixture(scope="module")
def display() -> FeatureDisplay:
    return FeatureDisplay.load()


def _model_dirs() -> list[Path]:
    """Every saved classifier's metadata (selected models and Phase 07 variants)."""
    return sorted(
        p.parent
        for p in (ROOT / "models").glob("module_*/*/metadata.json")
        if "features" in json.loads(p.read_text(encoding="utf-8"))
    )


def test_feature_display_covers_every_model_feature(display: FeatureDisplay) -> None:
    dirs = _model_dirs()
    assert dirs, "no model metadata found"
    for d in dirs:
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        feats = meta["features"]["numeric"] + meta["features"]["categorical"]
        missing = [f for f in feats if f not in display.features]
        assert not missing, f"{d.name}: not in feature_display.yaml: {missing}"
        assert display.outcome(meta["label"]), f"{d.name}: no outcome phrase for {meta['label']}"


def test_selected_models_in_xai_config_exist() -> None:
    for m in load_config("xai.yaml")["models"]:
        assert (ROOT / m["dir"] / "metadata.json").exists(), m["id"]


def _all_phrases(display: FeatureDisplay) -> list[str]:
    out = []
    for f, e in display.features.items():
        out.append(display.phrase(f, None))
        if e["kind"] == "numeric":
            out += [display.phrase(f, 0.0), display.phrase(f, 34.25)]
        elif e["kind"] == "binary":
            out += [display.phrase(f, 1.0), display.phrase(f, 0.0)]
        else:
            out += [display.phrase(f, v) for v in (e.get("values") or {})]
            out.append(display.phrase(f, "Some unseen value"))
    return out


def test_no_phrase_or_text_uses_banned_words(display: FeatureDisplay) -> None:
    phrases = _all_phrases(display)
    for p in phrases:
        assert not any(b in p.lower() for b in BANNED), p
        assert "you" not in p.lower().split(), p
    items = [{"phrase": p} for p in phrases]
    for k in range(0, len(items), 3):
        text = format_explanation(items[k : k + 3], items[k + 1 : k + 4], "of something")
        assert text.endswith(ENDING)
        lowered = text.lower()
        assert not any(b in lowered for b in BANNED)


@pytest.mark.parametrize(
    "bad", ["This causes harm", "high because of BMI", "You should test", "a diagnosis of diabetes"]
)
def test_check_text_rejects_banned_wording(bad: str) -> None:
    with pytest.raises(BannedWordError):
        check_text(bad)


def test_formatter_wording_and_ending() -> None:
    up = [{"phrase": "a BMI of 34.2 kg/m²"}, {"phrase": "age of 64 years"}]
    down = [{"phrase": "never smoking"}]
    text = format_explanation(up, down, "of an HbA1c of 5.7% or higher")
    assert text == (
        "Compared with the average profile in the model's training data, a BMI of 34.2 kg/m² "
        "and age of 64 years were most associated with a higher estimated risk of an HbA1c of "
        "5.7% or higher. Never smoking was most associated with a lower estimated risk. " + ENDING
    )
    empty = format_explanation([], [])
    assert "No feature was associated with a higher estimated risk." in empty
    assert empty.endswith(ENDING)


def test_value_text_and_phrases(display: FeatureDisplay) -> None:
    assert display.value_text("BMXBMI", 34.24) == "34.2 kg/m²"
    assert display.phrase("BMXBMI", 34.24) == "BMI of 34.2 kg/m²"
    assert display.value_text("LBXGH", 7.84) == "7.8%"
    assert display.value_text("number_emergency", 1.0) == "1 visit"
    assert display.value_text("number_emergency", 2.0) == "2 visits"
    assert display.phrase("told_high_bp", 1.0) == "having been told of high blood pressure"
    assert display.value_text("told_high_bp", 0.0) == "no"
    assert display.phrase("RIDRETH3", "nh_black") == "non-Hispanic Black race/ethnicity"
    assert display.phrase("age_ordinal", 7.0) == "age 70-79"
    assert (
        display.phrase("diag_1_group", "circulatory")
        == "primary diagnosis: a circulatory diagnosis"
    )
    assert display.phrase("BMXWAIST", float("nan")) == "waist circumference not provided"
    assert display.phrase("LBDHDD", None) == "HDL cholesterol not provided"
    assert display.phrase("admission_type", "Emergency") == 'admission type "Emergency"'
    with pytest.raises(KeyError):
        display.name("not_a_feature")


def test_yaml_parses_boolean_like_categories_as_text(display: FeatureDisplay) -> None:
    values: dict[str, Any] = display.entry("insulin")["values"]
    assert set(values) == {"No", "Steady", "Up", "Down"}
    assert set(display.entry("diabetesMed")["values"]) == {"Yes", "No"}
