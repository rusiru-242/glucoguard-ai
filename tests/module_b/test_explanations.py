"""Module B predictor with explanations: per-complication blocks, only for ``ok`` complications."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from modules.complication_intelligence.prediction.predictor import (
    COMPLICATIONS,
    MODEL_DIRS,
    RESEARCH_MODELS,
    ModuleBPredictor,
)
from shared.explainability.background import build_background
from tests.explainability.checks import check_block
from tests.module_b.test_predictor import FULL


@pytest.fixture(scope="module")
def predictor(models_dir: Path, trained: Any) -> ModuleBPredictor:
    root = trained[0]
    for d in {*MODEL_DIRS.values(), *RESEARCH_MODELS.values()}:
        build_background(models_dir / d, root, max_rows=200, seed=42)
    return ModuleBPredictor(models_dir=models_dir, root=root)


def test_every_ok_complication_is_explained(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one(FULL, explain=True)
    for n, c in res["complications"].items():
        assert c["status"] == "ok"
        check_block(c["explanation"], c["probability"])
        assert c["explanation"]["model_id"] == f"module_b.{MODEL_DIRS[n]}"


def test_insufficient_complication_has_no_explanation(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one({**FULL, "hba1c": None}, explain=True)
    comps = res["complications"]
    assert comps["cardiovascular"]["status"] == "ok" and "explanation" in comps["cardiovascular"]
    for n, c in comps.items():
        if c["status"] != "ok":
            assert "explanation" not in c, n


def test_explain_false_output_is_unchanged(predictor: ModuleBPredictor) -> None:
    plain = predictor.predict_one(FULL, include_exploratory=True)
    explained = predictor.predict_one(FULL, include_exploratory=True, explain=True)
    for c in explained["complications"].values():
        c.pop("explanation", None)
    assert explained == plain
    assert "explanation" not in plain["exploratory"]["cardiovascular_mortality"]


def test_not_applicable_never_explained(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one({**FULL, "diagnosed_diabetes": False}, explain=True)
    assert res["status"] == "not_applicable" and res["complications"] == {}


def test_batch_top3_columns(predictor: ModuleBPredictor) -> None:
    df = pd.DataFrame(
        [
            FULL,
            {**FULL, "patient_id": "p2", "hba1c": None},
            {**FULL, "patient_id": "p3", "diagnosed_diabetes": False},
        ]
    )
    plain = predictor.predict_batch(df)
    top = predictor.predict_batch(df, explain="top3")
    cols = [f"{n}_top_{d}" for n in COMPLICATIONS for d in ("increasing", "decreasing")]
    assert not set(cols) & set(plain.results.columns)
    pd.testing.assert_frame_equal(top.results.drop(columns=cols), plain.results)
    by = top.results.set_index("patient_id")
    assert by.loc["p1", cols].notna().all()
    for n in COMPLICATIONS:
        has = pd.notna(by.loc["p2", f"{n}_top_increasing"])
        assert has == (by.loc["p2", f"{n}_status"] == "ok")
    assert by.loc["p3", cols].isna().all()
