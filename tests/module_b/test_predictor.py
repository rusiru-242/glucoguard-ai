"""Module B predictor: eligibility, per-complication insufficient_data, survival opt-in, batch."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from modules.complication_intelligence.prediction.predictor import (
    COMPLICATIONS,
    ModelIntegrityError,
    ModuleBPredictor,
)
from modules.complication_intelligence.prediction.schema import ModuleBInput

FULL: dict[str, Any] = {
    "patient_id": "p1",
    "age_years": 62,
    "diagnosed_diabetes": True,
    "sex": "female",
    "race_ethnicity": "nh_asian",
    "income_poverty_ratio": 2.1,
    "age_at_diagnosis": 50,
    "taking_insulin": False,
    "taking_diabetes_pills": True,
    "hba1c": 7.8,
    "bmi": 31.2,
    "waist_cm": 104,
    "systolic_bp": 138,
    "diastolic_bp": 76,
    "told_high_bp": True,
    "on_bp_medication": True,
    "total_cholesterol": 182,
    "hdl_cholesterol": 44,
    "uric_acid": 5.9,
    "bun": 18,
    "smoking_status": "former",
    "history_of_cvd": False,
}


@pytest.fixture(scope="module")
def predictor(models_dir: Path, trained: Any) -> ModuleBPredictor:
    root = trained[0]
    return ModuleBPredictor(models_dir=models_dir, root=root)


def test_full_record_scores_all_four(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one(FULL)
    assert res["status"] == "ok"
    assert set(res["complications"]) == set(COMPLICATIONS)
    for name, c in res["complications"].items():
        meta = predictor.models[name].metadata
        assert c["status"] == "ok"
        assert 0 <= c["probability"] <= 1
        assert c["threshold"] == round(meta["threshold"]["value"], 4)
        assert c["risk_category"] in meta["threshold"]["categories"].values()
        assert c["model_version"] == meta["version"]
        assert c["validation_sensitivity"] == meta["validation_at_threshold"]["sensitivity"]
        assert c["validation_ppv"] == meta["validation_at_threshold"]["ppv"]
    assert "not a clinical diagnosis tool" in res["disclaimer"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [({"diagnosed_diabetes": False}, "not diagnosed"), ({"age_years": 18}, "under 20")],
)
def test_not_applicable(predictor: ModuleBPredictor, change: dict, reason: str) -> None:
    rec = {**FULL, **change}
    if "age_years" in change:
        rec.pop("age_at_diagnosis")
    res = predictor.predict_one(rec)
    assert res["status"] == "not_applicable"
    assert res["complications"] == {}
    assert reason in res["reasons"][0]


def test_missing_core_field_blocks_only_its_complications(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one({k: v for k, v in FULL.items() if k != "hba1c"})
    by = {n: c["status"] for n, c in res["complications"].items()}
    needs_a1c = {n for n, m in predictor.models.items() if "hba1c" in m.metadata["core_fields"]}
    assert needs_a1c and needs_a1c != set(COMPLICATIONS)
    for n in COMPLICATIONS:
        assert by[n] == ("insufficient_data" if n in needs_a1c else "ok")
    assert res["status"] == "ok"
    bad = res["complications"][next(iter(needs_a1c))]
    assert bad["probability"] is None and "hba1c" in bad["reasons"][0]


def test_all_complications_insufficient(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one({"diagnosed_diabetes": True, "bmi": 30})
    assert res["status"] == "insufficient_data"
    assert all(c["status"] == "insufficient_data" for c in res["complications"].values())


def test_duration_from_either_source(predictor: ModuleBPredictor) -> None:
    a = predictor.predict_one(FULL)
    rec = {k: v for k, v in FULL.items() if k != "age_at_diagnosis"}
    b = predictor.predict_one({**rec, "diabetes_duration_years": 12})
    for n in COMPLICATIONS:
        assert a["complications"][n]["probability"] == b["complications"][n]["probability"]
    with pytest.raises(ValidationError):
        ModuleBInput.model_validate({**FULL, "diabetes_duration_years": 3})


def test_age_capped_at_each_models_training_top_code(predictor: ModuleBPredictor) -> None:
    caps = {n: m.age_cap for n, m in predictor.models.items()}
    assert caps["neuropathy"] == 85 and caps["kidney"] == 80
    base = {k: v for k, v in FULL.items() if k != "age_at_diagnosis"}
    base["diabetes_duration_years"] = 20
    at80 = predictor.predict_one({**base, "age_years": 80})["complications"]
    at83 = predictor.predict_one({**base, "age_years": 83})["complications"]
    assert at83["kidney"]["probability"] == at80["kidney"]["probability"]
    assert at83["neuropathy"]["probability"] != at80["neuropathy"]["probability"]
    assert any("top-code" in n for n in at83["kidney"]["notes"])
    assert not any("top-code" in n for n in at83["neuropathy"]["notes"])


def test_survival_hidden_by_default(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one(FULL)
    assert "exploratory" not in res
    assert "cardiovascular_survival" not in res["complications"]
    batch = predictor.predict_batch(pd.DataFrame([FULL]))
    assert not any(c.startswith("cardiovascular_mortality") for c in batch.results.columns)


def test_survival_returned_on_request(predictor: ModuleBPredictor) -> None:
    res = predictor.predict_one(FULL, include_exploratory=True)
    e = res["exploratory"]["cardiovascular_mortality"]
    assert e["exploratory"] is True and e["status"] == "ok"
    assert 0 <= e["probability"] <= 1
    assert e["events"]["train"] > 0
    batch = predictor.predict_batch(pd.DataFrame([FULL]), include_exploratory=True)
    assert bool(batch.results.loc[0, "cardiovascular_mortality_exploratory"])


def test_batch_with_mixed_rows(predictor: ModuleBPredictor, tmp_path: Path) -> None:
    rows = [
        FULL,
        {**FULL, "patient_id": "p2", "diagnosed_diabetes": False},
        {**FULL, "patient_id": "p3", "systolic_bp": 500},  # invalid
        {**{k: v for k, v in FULL.items() if k != "hba1c"}, "patient_id": "p4"},
        {"patient_id": "p5", "diagnosed_diabetes": True},
        {**FULL, "patient_id": "p6", "sex": "unknown"},  # invalid
    ]
    df = pd.DataFrame(rows)
    df["unused_column"] = 1
    path = tmp_path / "batch.csv"
    df.to_csv(path, index=False)
    batch = predictor.predict_batch(path)
    res = batch.results
    assert list(res["patient_id"]) == ["p1", "p2", "p3", "p4", "p5", "p6"]
    assert list(res["status"]) == [
        "ok",
        "not_applicable",
        "invalid",
        "ok",
        "insufficient_data",
        "invalid",
    ]
    assert [e["row"] for e in batch.errors] == [3, 6]
    assert batch.summary["ignored_columns"] == ["unused_column"]
    assert res.loc[3, "kidney_status"] == "insufficient_data"
    assert res.loc[3, "cardiovascular_status"] == "ok"
    # batch and individual give the same probability
    one = predictor.predict_one(FULL)
    for n in COMPLICATIONS:
        assert res.loc[0, f"{n}_probability"] == one["complications"][n]["probability"]


def test_predictor_matches_training_features(predictor: ModuleBPredictor, trained: Any) -> None:
    """Scoring the stored validation features equals going through the friendly schema."""
    root, cfg, results, _ = trained
    kidney = next(r for r in results if r.name == "kidney")
    frame = kidney.metadata["training_data"]["val"]["file"]
    df = pd.read_parquet(root / frame).iloc[:25]
    recs = pd.DataFrame(
        {
            "age_years": df["RIDAGEYR"],
            "diagnosed_diabetes": True,
            "sex": df["RIAGENDR"],
            "race_ethnicity": df["RIDRETH3"],
            "income_poverty_ratio": df["INDFMPIR"],
            "diabetes_duration_years": df["diabetes_duration"],
            "hba1c": df["LBXGH"],
            "bmi": df["BMXBMI"],
            "waist_cm": df["BMXWAIST"],
            "systolic_bp": df["sbp_mean"],
            "diastolic_bp": df["dbp_mean"],
            "total_cholesterol": df["LBXTC"],
            "hdl_cholesterol": df["LBDHDD"],
            "uric_acid": df["LBXSUA"],
            "bun": df["LBXSBU"],
            "smoking_status": df["smoking_status"],
        }
    )
    m = predictor.models["kidney"]
    # inputs the synthetic table holds only in derived form are copied across
    X = predictor._features(
        [{**row, "DIQ050": None, "DIQ070": None} for row in _rows(predictor, recs)]
    )
    X["hypertension"] = df["hypertension"].to_numpy()
    X["diabetes_treatment"] = df["diabetes_treatment"].to_numpy()
    expected = m.model.predict_proba(df[m.features])[:, 1]
    got = m.model.predict_proba(X[m.features])[:, 1]
    np.testing.assert_allclose(got, expected, atol=1e-6)


def _rows(predictor: ModuleBPredictor, recs: pd.DataFrame) -> list[dict[str, Any]]:
    from modules.complication_intelligence.prediction.predictor import _to_row
    from modules.early_detection.prediction.predictor import _clean_raw

    out = []
    for raw in recs.astype(object).where(pd.notna(recs), None).to_dict(orient="records"):
        rec = ModuleBInput.model_validate(_clean_raw(raw))
        out.append(_to_row(rec))
    return out


def test_hash_mismatch_is_refused(models_dir: Path, trained: Any, tmp_path: Path) -> None:
    import shutil

    copy_dir = tmp_path / "models"
    shutil.copytree(models_dir, copy_dir)
    meta_path = copy_dir / "eye" / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["model_sha256"] = "0" * 64
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ModelIntegrityError):
        ModuleBPredictor(models_dir=copy_dir, root=trained[0])


def test_batch_file_keeps_text_ids_and_blank_markers(
    predictor: ModuleBPredictor, tmp_path: Path
) -> None:
    """Shared safe reader: IDs "NA"/"None"/"NULL" survive; "NA" is blank; "None" is not."""
    rows = [
        {**FULL, "patient_id": "NA"},
        {**FULL, "patient_id": "None", "income_poverty_ratio": "NA"},
        {**FULL, "patient_id": "NULL", "income_poverty_ratio": "None"},
    ]
    path = tmp_path / "ids.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    res = predictor.predict_batch(path).results
    assert list(res["patient_id"]) == ["NA", "None", "NULL"]
    assert list(res["status"]) == ["ok", "ok", "invalid"]
    one = predictor.predict_one({k: v for k, v in FULL.items() if k != "income_poverty_ratio"})
    assert res.loc[1, "kidney_probability"] == one["complications"]["kidney"]["probability"]
