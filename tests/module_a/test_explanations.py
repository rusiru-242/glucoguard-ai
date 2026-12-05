"""Module A predictor with explanations (synthetic models, backgrounds from synthetic TRAIN)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from modules.early_detection.prediction.predictor import ModuleAPredictor
from shared.explainability.background import build_background
from tests.explainability.checks import check_block
from tests.module_a.test_predictor import GOOD

TOP_COLS = [
    "top_increasing",
    "top_decreasing",
    "lab_test_top_increasing",
    "lab_test_top_decreasing",
]


@pytest.fixture(scope="module")
def predictor(models_dir: Path) -> ModuleAPredictor:
    root = models_dir.parents[1]
    for label in ("elevated_risk", "undiagnosed_diabetes"):
        build_background(models_dir / label, root, max_rows=200, seed=42)
    return ModuleAPredictor(models_dir=models_dir, root=root)


def test_explain_adds_blocks_for_both_models(predictor: ModuleAPredictor) -> None:
    res = predictor.predict_one(GOOD, explain=True)
    assert res["status"] == "ok"
    check_block(res["explanation"], res["probability"])
    check_block(res["lab_test_explanation"], res["undiagnosed_diabetes_probability"])
    assert res["explanation"]["model_id"] == "module_a.elevated_risk"
    assert res["explanation"]["model_version"] == res["model_version"]


def test_explain_false_output_is_unchanged(predictor: ModuleAPredictor) -> None:
    plain = predictor.predict_one(GOOD)
    explained = predictor.predict_one(GOOD, explain=True)
    assert "explanation" not in plain and "lab_test_explanation" not in plain
    trimmed = {k: v for k, v in explained.items() if not k.endswith("explanation")}
    assert trimmed == plain


def test_same_input_same_explanation(predictor: ModuleAPredictor) -> None:
    a = predictor.predict_one(GOOD, explain=True)["explanation"]
    b = predictor.predict_one(GOOD, explain=True)["explanation"]
    assert a == b


@pytest.mark.parametrize(
    "change",
    [{"age_years": 15}, {"pregnant": True}, {"diagnosed_diabetes": True}, {"systolic_bp": None}],
)
def test_non_ok_results_never_get_explanations(predictor: ModuleAPredictor, change: dict) -> None:
    res = predictor.predict_one({**GOOD, **change}, explain=True)
    assert res["status"] in {"not_applicable", "insufficient_data"}
    assert "explanation" not in res and "lab_test_explanation" not in res


def test_batch_top3_columns(predictor: ModuleAPredictor) -> None:
    df = pd.DataFrame(
        [
            GOOD,
            {**GOOD, "patient_id": "p2", "age_years": 15},
            {**GOOD, "patient_id": "p3", "bmi": 500},
        ]
    )
    plain = predictor.predict_batch(df)
    top = predictor.predict_batch(df, explain="top3")
    assert not set(TOP_COLS) & set(plain.results.columns)
    pd.testing.assert_frame_equal(top.results.drop(columns=TOP_COLS), plain.results)
    by = top.results.set_index("patient_id")
    assert by.loc["p1", "status"] == "ok" and isinstance(by.loc["p1", "top_increasing"], str)
    for pid in ("p2", "p3"):  # not_applicable and invalid
        assert by.loc[pid, TOP_COLS].isna().all()
    single = predictor.predict_one(GOOD, explain=True)["explanation"]
    first = single["top_increasing"][0]
    assert by.loc["p1", "top_increasing"].startswith(f"{first['name']} ({first['value_display']})")
    with pytest.raises(ValueError, match="explain must be one of"):
        predictor.predict_batch(df, explain="all")
