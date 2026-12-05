"""Module B serves the reduced kidney model by default; the full model is research-only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from modules.complication_intelligence.prediction.predictor import ModuleBPredictor
from tests.module_b.test_predictor import FULL

KIDNEY_ONLY_FULL = {"LBXSBU", "LBXSUA"}


@pytest.fixture(scope="module")
def predictor(models_dir: Path, trained: Any) -> ModuleBPredictor:
    return ModuleBPredictor(models_dir=models_dir, root=trained[0])


def test_default_kidney_is_reduced_model(predictor: ModuleBPredictor) -> None:
    m = predictor.models["kidney"]
    assert m.metadata["complication"] == "kidney_reduced"
    assert not KIDNEY_ONLY_FULL & set(m.features)
    res = predictor.predict_one(FULL)
    assert set(res["complications"]) == {"kidney", "cardiovascular", "eye", "neuropathy"}
    kidney = res["complications"]["kidney"]
    assert kidney["model_version"] == m.version
    assert any("reduced kidney model" in n for n in kidney["notes"])
    assert "research_model" not in kidney


def test_default_kidney_needs_no_bun_or_uric_acid(predictor: ModuleBPredictor) -> None:
    with_labs = predictor.predict_one(FULL)["complications"]["kidney"]
    without = predictor.predict_one({**FULL, "bun": None, "uric_acid": None})["complications"]
    assert without["kidney"]["status"] == "ok"
    assert without["kidney"]["probability"] == with_labs["probability"]


def test_full_kidney_model_only_on_request(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one(FULL, include_research_models=True)
    full = res["complications"]["kidney_full"]
    assert full["research_model"] is True
    assert full["model_version"] == predictor.research_models["kidney_full"].version
    assert predictor.research_models["kidney_full"].metadata["complication"] == "kidney"
    assert any("research model" in n for n in full["notes"])
    assert res["complications"]["kidney"] == predictor.predict_one(FULL)["complications"]["kidney"]


def test_batch_research_columns_only_on_request(predictor: ModuleBPredictor) -> None:
    df = pd.DataFrame([FULL])
    plain = predictor.predict_batch(df).results
    research = predictor.predict_batch(df, include_research_models=True).results
    assert not any(c.startswith("kidney_full_") for c in plain.columns)
    assert research.loc[0, "kidney_full_status"] == "ok"
    assert research.loc[0, "kidney_probability"] == plain.loc[0, "kidney_probability"]
