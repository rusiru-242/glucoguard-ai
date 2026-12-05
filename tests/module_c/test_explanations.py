"""Module C predictor with explanations."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from modules.hospital_outcome.prediction.predictor import ModuleCPredictor
from shared.explainability.background import build_background
from tests.explainability.checks import check_block
from tests.module_c.test_predictor import BASE, _rec

TOP_COLS = ["top_increasing", "top_decreasing"]


@pytest.fixture(scope="module")
def predictor(models_dir: Path, project: Path) -> ModuleCPredictor:
    build_background(models_dir / "readmit_30d", project, max_rows=200, seed=42)
    return ModuleCPredictor(models_dir, root=project)


def test_explain_adds_block(predictor: ModuleCPredictor) -> None:
    res = predictor.predict_one(BASE, explain=True)
    assert res["status"] == "ok"
    check_block(res["explanation"], res["probability"])
    assert res["explanation"]["model_id"] == "module_c.readmit_30d"


def test_explain_false_output_is_unchanged_and_deterministic(predictor: ModuleCPredictor) -> None:
    plain = predictor.predict_one(BASE)
    a = predictor.predict_one(BASE, explain=True)
    b = predictor.predict_one(BASE, explain=True)
    assert a["explanation"] == b["explanation"]
    assert {k: v for k, v in a.items() if k != "explanation"} == plain


@pytest.mark.parametrize("change", [{"discharge_disposition": 11}, {"diag_1": ...}])
def test_non_ok_results_never_get_explanations(predictor: ModuleCPredictor, change: dict) -> None:
    res = predictor.predict_one(_rec(**change), explain=True)
    assert res["status"] in {"not_applicable", "insufficient_data"}
    assert "explanation" not in res


def test_batch_top3_columns(predictor: ModuleCPredictor) -> None:
    df = pd.DataFrame(
        [
            BASE,
            _rec(patient_id="p2", discharge_disposition=11),
            _rec(patient_id="p3", medical_specialty="Dentistry"),
        ]
    )
    plain = predictor.predict_batch(df)
    top = predictor.predict_batch(df, explain="top3")
    pd.testing.assert_frame_equal(top.results.drop(columns=TOP_COLS), plain.results)
    by = top.results.set_index("patient_id")
    assert by.loc["p1", TOP_COLS].notna().all()
    assert by.loc["p2", "status"] == "not_applicable" and by.loc["p2", TOP_COLS].isna().all()
    assert by.loc["p3", "status"] == "invalid" and by.loc["p3", TOP_COLS].isna().all()
