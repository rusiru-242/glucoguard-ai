"""Module A predictor: schema ranges, eligibility, thresholds from metadata, batch handling."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from modules.early_detection.prediction.predictor import (
    DISCLAIMER,
    ModelIntegrityError,
    ModuleAPredictor,
)
from modules.early_detection.prediction.schema import ModuleAInput
from shared.utilities.download import sha256_file

GOOD: dict[str, Any] = {
    "patient_id": "p1",
    "age_years": 52,
    "sex": "female",
    "race_ethnicity": "nh_black",
    "education": "some_college",
    "income_poverty_ratio": 2.1,
    "bmi": 31.4,
    "waist_cm": 104,
    "height_cm": 162,
    "weight_kg": 82.4,
    "systolic_bp": 134,
    "diastolic_bp": 82,
    "told_high_bp": True,
    "on_bp_medication": True,
    "told_high_cholesterol": False,
    "total_cholesterol": 205,
    "hdl_cholesterol": 48,
    "uric_acid": 5.9,
    "creatinine": 0.82,
    "sedentary_minutes_per_day": 420,
    "drank_alcohol_past_year": True,
    "drinks_per_day": 1,
    "smoking_status": "former",
}


@pytest.fixture(scope="module")
def predictor(models_dir: Path) -> ModuleAPredictor:
    return ModuleAPredictor(models_dir=models_dir, root=models_dir.parents[1])


def _copy_models(models_dir: Path, dest: Path) -> Path:
    shutil.copytree(models_dir, dest)
    return dest


# ------------------------------------------------------------------ schema
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("age_years", 130),
        ("age_years", -1),
        ("bmi", 5),
        ("bmi", 95),
        ("systolic_bp", 300),
        ("systolic_bp", 40),
        ("waist_cm", 20),
        ("income_poverty_ratio", 7),
        ("sex", "unknown"),
        ("smoking_status", "sometimes"),
    ],
)
def test_schema_rejects_out_of_range_values(field: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        ModuleAInput.model_validate({**GOOD, field: value})


def test_schema_cross_field_rules_and_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ModuleAInput.model_validate({**GOOD, "diastolic_bp": 140})
    with pytest.raises(ValidationError):
        ModuleAInput.model_validate({**GOOD, "hdl_cholesterol": 210})
    with pytest.raises(ValidationError):
        ModuleAInput.model_validate({**GOOD, "drank_alcohol_past_year": False})
    with pytest.raises(ValidationError):
        ModuleAInput.model_validate({**GOOD, "hba1c": 6.1})  # extra fields forbidden
    schema = ModuleAInput.model_json_schema()
    assert schema["properties"]["systolic_bp"]["unit"] == "mmHg"
    assert schema["properties"]["bmi"]["nhanes"] == "BMXBMI"


# ------------------------------------------------------------------ individual
def test_predict_one_ok(predictor: ModuleAPredictor) -> None:
    out = predictor.predict_one(GOOD)
    assert out["status"] == "ok"
    assert 0 <= out["probability"] <= 1
    assert out["risk_category"] in {"Lower risk", "Elevated risk"}
    assert out["threshold"] == pytest.approx(predictor.primary.threshold, abs=1e-4)
    assert out["model_version"] == predictor.primary.version
    assert isinstance(out["recommend_lab_test"], bool)
    text = "Consider an HbA1c or fasting glucose test"
    assert out["recommend_lab_test_text"] == (text if out["recommend_lab_test"] else None)
    assert out["disclaimer"] == DISCLAIMER and "not a clinical diagnosis" in DISCLAIMER
    assert out["patient_id"] == "p1"
    expected = "Elevated risk" if out["probability"] >= out["threshold"] else "Lower risk"
    assert out["risk_category"] == expected


@pytest.mark.parametrize(
    "change",
    [
        {"age_years": 19},
        {"pregnant": True},
        {"diagnosed_diabetes": True},
        {"taking_diabetes_medication": True},
    ],
)
def test_not_applicable(predictor: ModuleAPredictor, change: dict[str, Any]) -> None:
    out = predictor.predict_one({**GOOD, **change})
    assert out["status"] == "not_applicable"
    assert out["probability"] is None and out["risk_category"] is None
    assert out["reasons"]


@pytest.mark.parametrize(
    "drop",
    [
        ["age_years"],
        ["sex"],
        ["systolic_bp", "diastolic_bp"],
        ["bmi", "waist_cm", "height_cm"],
    ],
)
def test_insufficient_data(predictor: ModuleAPredictor, drop: list[str]) -> None:
    rec = {k: v for k, v in GOOD.items() if k not in drop}
    out = predictor.predict_one(rec)
    assert out["status"] == "insufficient_data"
    assert out["probability"] is None
    assert any("missing core field" in r for r in out["reasons"])


def test_bmi_or_waist_is_enough(predictor: ModuleAPredictor) -> None:
    only_waist = {k: v for k, v in GOOD.items() if k not in {"bmi", "height_cm", "weight_kg"}}
    assert predictor.predict_one(only_waist)["status"] == "ok"
    from_ht_wt = {k: v for k, v in GOOD.items() if k not in {"bmi", "waist_cm"}}
    out = predictor.predict_one(from_ht_wt)
    assert out["status"] == "ok"
    assert any("BMI computed" in n for n in out["notes"])


def test_optional_fields_may_be_missing(predictor: ModuleAPredictor) -> None:
    core = {"age_years": 45, "sex": "male", "bmi": 27, "systolic_bp": 125}
    out = predictor.predict_one(core)
    assert out["status"] == "ok"
    assert "total_cholesterol" in out["missing_optional_fields"]


def test_age_above_top_code_is_capped(predictor: ModuleAPredictor) -> None:
    out = predictor.predict_one({**GOOD, "age_years": 95})
    assert out["status"] == "ok" and any("80" in n for n in out["notes"])
    assert out["probability"] == predictor.predict_one({**GOOD, "age_years": 80})["probability"]


# ------------------------------------------------------------------ thresholds from metadata
def _set_threshold(models_dir: Path, label: str, value: float) -> None:
    path = models_dir / label / "metadata.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta["threshold"]["value"] = value
    path.write_text(json.dumps(meta), encoding="utf-8")


def test_thresholds_come_from_metadata(models_dir: Path, tmp_path: Path) -> None:
    d = _copy_models(models_dir, tmp_path / "models")
    _set_threshold(d, "elevated_risk", 0.0)
    _set_threshold(d, "undiagnosed_diabetes", 0.0)
    low = ModuleAPredictor(models_dir=d, root=models_dir.parents[1]).predict_one(GOOD)
    assert low["threshold"] == 0.0 and low["risk_category"] == "Elevated risk"
    assert low["recommend_lab_test"] is True
    assert low["recommend_lab_test_text"] == "Consider an HbA1c or fasting glucose test"
    _set_threshold(d, "elevated_risk", 1.01)
    _set_threshold(d, "undiagnosed_diabetes", 1.01)
    high = ModuleAPredictor(models_dir=d, root=models_dir.parents[1]).predict_one(GOOD)
    assert high["risk_category"] == "Lower risk"
    assert high["recommend_lab_test"] is False and high["recommend_lab_test_text"] is None


def test_tampered_model_is_rejected(models_dir: Path, tmp_path: Path) -> None:
    d = _copy_models(models_dir, tmp_path / "models")
    with (d / "elevated_risk" / "model.joblib").open("ab") as fh:
        fh.write(b"tampered")
    assert (
        sha256_file(d / "elevated_risk" / "model.joblib")
        != json.loads((d / "elevated_risk" / "metadata.json").read_text(encoding="utf-8"))[
            "model_sha256"
        ]
    )
    with pytest.raises(ModelIntegrityError):
        ModuleAPredictor(models_dir=d, root=models_dir.parents[1])


# ------------------------------------------------------------------ batch
def _mixed_batch() -> pd.DataFrame:
    rows = [
        GOOD,
        {**GOOD, "patient_id": "bad-bmi", "bmi": 500},
        {**GOOD, "patient_id": "child", "age_years": 15},
        {"patient_id": "sparse", "age_years": 40, "sex": "male"},
        {**GOOD, "patient_id": "bad-sex", "sex": "x", "systolic_bp": "high"},
        {
            **GOOD,
            "patient_id": "p6",
            "age_years": 33,
            "drank_alcohol_past_year": "no",
            "drinks_per_day": None,
        },
    ]
    df = pd.DataFrame(rows)
    df["notes_column"] = "ignored"
    return df


def test_batch_with_mixed_rows(predictor: ModuleAPredictor) -> None:
    batch = predictor.predict_batch(_mixed_batch())
    res = batch.results
    assert len(res) == 6 and list(res["row"]) == [1, 2, 3, 4, 5, 6]
    assert list(res["status"]) == [
        "ok",
        "invalid",
        "not_applicable",
        "insufficient_data",
        "invalid",
        "ok",
    ]
    assert list(res["patient_id"]) == ["p1", "bad-bmi", "child", "sparse", "bad-sex", "p6"]
    assert [e["row"] for e in batch.errors] == [2, 5]
    assert len(batch.errors[1]["errors"]) == 2  # both bad fields reported
    s = batch.summary
    assert s["rows"] == 6
    assert s["status"] == {"ok": 2, "invalid": 2, "not_applicable": 1, "insufficient_data": 1}
    assert sum(s["risk_category"].values()) == 2
    assert s["ignored_columns"] == ["notes_column"]
    single = predictor.predict_one(GOOD)
    assert res.loc[0, "probability"] == pytest.approx(single["probability"])


@pytest.mark.parametrize("suffix", [".csv", ".xlsx"])
def test_batch_from_file(predictor: ModuleAPredictor, tmp_path: Path, suffix: str) -> None:
    df = _mixed_batch()
    path = tmp_path / f"in{suffix}"
    if suffix == ".csv":
        df.to_csv(path, index=False)
    else:
        df.to_excel(path, index=False)
    batch = predictor.predict_batch(path)
    assert batch.summary["status"]["ok"] == 2
    assert batch.results.loc[0, "patient_id"] == "p1"


def test_batch_rejects_unknown_file_type(predictor: ModuleAPredictor, tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        predictor.predict_batch(p)


def test_predict_cli_writes_results(models_dir: Path, tmp_path: Path) -> None:
    from scripts.predict_module_a import main

    src = tmp_path / "people.csv"
    _mixed_batch().to_csv(src, index=False)
    out = tmp_path / "results.csv"
    assert main([str(src), "-o", str(out), "--models-dir", str(models_dir)]) == 0
    res = pd.read_csv(out)
    assert len(res) == 6 and "risk_category" in res.columns


def test_predictor_features_match_training_tables(
    predictor: ModuleAPredictor, models_dir: Path
) -> None:
    """Friendly inputs -> predictor must give the same probabilities as the stored features."""
    from modules.early_detection.prediction.schema import FIELD_MAP
    from modules.early_detection.training.data import load_data_config, load_training_config

    root = models_dir.parents[1]
    data_cfg = load_data_config(load_training_config())
    val = pd.read_parquet(root / data_cfg["output"]["processed_dir"] / "val.parquet").head(60)
    inputs = pd.DataFrame({f: val[c] for f, c in FIELD_MAP.items()})
    for col in (
        "told_high_bp",
        "on_bp_medication",
        "told_high_cholesterol",
        "drank_alcohol_past_year",
    ):
        inputs[col] = inputs[col].map({1.0: True, 0.0: False})
    batch = predictor.predict_batch(inputs)
    ok = batch.results["status"].eq("ok").to_numpy()
    assert ok.sum() >= 50
    direct = predictor.primary.model.predict_proba(val[predictor.primary.features])[:, 1]
    got = batch.results.loc[ok, "probability"].to_numpy(dtype=float)
    assert got == pytest.approx(direct[ok].round(4), abs=1e-4)


def test_missing_core_mask_matches_predictor_eligibility(
    predictor: ModuleAPredictor, models_dir: Path
) -> None:
    from modules.early_detection.prediction.schema import FIELD_MAP, missing_core_mask

    rng = np.random.default_rng(3)
    root = models_dir.parents[1]
    val = pd.read_parquet(root / "datasets/early_detection/processed/val.parquet").head(200)
    val = val.copy()
    for col in ("sbp_mean", "BMXBMI", "BMXWAIST", "BMXHT", "RIAGENDR"):
        val.loc[rng.random(len(val)) < 0.3, col] = None
    inputs = pd.DataFrame({f: val[c] for f, c in FIELD_MAP.items()})
    for col in (
        "told_high_bp",
        "on_bp_medication",
        "told_high_cholesterol",
        "drank_alcohol_past_year",
    ):
        inputs[col] = inputs[col].map({1.0: True, 0.0: False})
    inputs["diastolic_bp"] = None  # avoid dbp >= sbp checks when sbp is blanked
    res = predictor.predict_batch(inputs).results
    assert (res["status"] == "insufficient_data").to_numpy().tolist() == (
        missing_core_mask(val).to_numpy().tolist()
    )


def test_batch_file_keeps_text_ids_and_blank_markers(
    predictor: ModuleAPredictor, tmp_path: Path
) -> None:
    """Shared safe reader: IDs "NA"/"None"/"NULL" survive; "NA" is blank; "None" is not."""
    rows = [
        {**GOOD, "patient_id": "NA"},
        {**GOOD, "patient_id": "None", "income_poverty_ratio": "NA"},
        {**GOOD, "patient_id": "NULL", "income_poverty_ratio": "None"},
    ]
    path = tmp_path / "ids.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    res = predictor.predict_batch(path).results
    assert list(res["patient_id"]) == ["NA", "None", "NULL"]
    assert list(res["status"]) == ["ok", "ok", "invalid"]
    assert "income_poverty_ratio" in res.loc[1, "missing_optional_fields"]
