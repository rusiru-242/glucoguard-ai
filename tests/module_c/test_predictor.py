"""Module C predictor: thresholds from metadata, diagnosis inputs, eligibility, batch."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from modules.early_detection.prediction.predictor import ModelIntegrityError
from modules.hospital_outcome.prediction.diagnosis import (
    DiagnosisError,
    diagnosis_group,
    icd10_group,
)
from modules.hospital_outcome.prediction.predictor import InputError, ModuleCPredictor
from modules.hospital_outcome.training.data import (
    load_data_config,
    load_split,
    load_training_config,
)
from modules.hospital_outcome.training.features import AGE_BANDS

BASE: dict[str, Any] = {
    "patient_id": "p1",
    "age_band": "[70-80)",
    "gender": "Female",
    "race": "Caucasian",
    "admission_type": 1,
    "discharge_disposition": 1,
    "admission_source": 7,
    "time_in_hospital": 5,
    "num_lab_procedures": 40,
    "num_procedures": 1,
    "num_medications": 15,
    "number_outpatient": 0,
    "number_emergency": 0,
    "number_inpatient": 2,
    "number_diagnoses": 9,
    "payer_code": "MC",
    "medical_specialty": "Cardiology",
    "diag_1": "428",
    "diag_2": "250.01",
    "diag_3_group": "respiratory",
    "max_glu_serum": "None",
    "A1Cresult": ">8",
    "insulin": "Up",
    "metformin": "No",
    "n_meds_used": 2,
    "n_meds_changed": 1,
    "n_meds_up": 1,
    "n_meds_down": 0,
    "medication_changed": True,
    "on_diabetes_medication": True,
}


@pytest.fixture(scope="module")
def predictor(models_dir: Path, project: Path) -> ModuleCPredictor:
    return ModuleCPredictor(models_dir, root=project)


def _rec(**kw: Any) -> dict[str, Any]:
    r = dict(BASE)
    for k, v in kw.items():
        if v is ... and k in r:
            del r[k]
        elif v is not ...:
            r[k] = v
    return r


# ---------------------------------------------------------------- thresholds / output
def test_ok_output_uses_both_operating_points_from_metadata(
    predictor: ModuleCPredictor, models_dir: Path
) -> None:
    md = json.loads((models_dir / "readmit_30d" / "metadata.json").read_text(encoding="utf-8"))
    ops = md["operating_points"]
    out = predictor.predict_one(BASE)
    assert out["status"] == "ok" and 0 <= out["probability"] <= 1
    assert out["primary_threshold"] == round(ops["primary"]["threshold"], 4)
    assert out["capacity_threshold"] == round(ops["capacity"]["threshold"], 4)
    assert out["primary_validation_sensitivity"] == ops["primary"]["validation"]["sensitivity"]
    assert out["capacity_validation_ppv"] == ops["capacity"]["validation"]["ppv"]
    assert out["model_version"] == md["version"]
    assert "not a clinical decision tool" in out["disclaimer"]


def test_three_tiers_follow_the_loaded_thresholds(predictor: ModuleCPredictor) -> None:
    p = predictor.predict_one(BASE)["probability"]
    md = predictor.m.metadata
    names = md["risk_tiers"]["names"]
    assert names == {"lower": "Lower risk", "elevated": "Elevated risk", "high": "High risk"}
    old = json.loads(json.dumps(md["operating_points"]))
    cases = [  # (primary, capacity) -> expected tier for probability p
        ((p + 0.01, p + 0.02), "lower", False),
        ((p - 0.01, p + 0.01), "elevated", False),
        ((p - 0.02, p - 0.01), "high", True),
        ((p - 0.01, p), "high", True),  # at the capacity threshold -> high
    ]
    try:
        for (prim, cap), key, top in cases:
            md["operating_points"]["primary"]["threshold"] = prim
            md["operating_points"]["capacity"]["threshold"] = cap
            out = predictor.predict_one(BASE)
            assert out["risk_category"] == names[key]
            assert out["in_top_20_percent"] is top
            tier = next(t for t in md["risk_tiers"]["validation"] if t["tier"] == key)
            assert out["risk_tier_validation_rate"] == tier["observed_rate"]
    finally:
        md["operating_points"] = old


def test_tampered_model_or_threshold_is_refused(models_dir: Path, tmp_path: Path) -> None:
    dst = tmp_path / "readmit_30d"
    shutil.copytree(models_dir / "readmit_30d", dst)
    meta = json.loads((dst / "metadata.json").read_text(encoding="utf-8"))
    bad = dict(meta, model_sha256="0" * 64)
    (dst / "metadata.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ModelIntegrityError):
        ModuleCPredictor(tmp_path)
    meta["threshold"] = dict(meta["threshold"], value=meta["threshold"]["value"] + 0.1)
    (dst / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ModelIntegrityError):
        ModuleCPredictor(tmp_path)
    meta["threshold"]["value"] -= 0.1
    meta["risk_tiers"]["bounds"]["capacity"] += 0.05  # tiers must reuse the stored thresholds
    (dst / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ModelIntegrityError):
        ModuleCPredictor(tmp_path)


# ---------------------------------------------------------------- diagnoses
@pytest.mark.parametrize(
    ("icd9", "icd10", "group"),
    [
        ("428", "I50.9", "circulatory"),
        ("486", "J18.9", "respiratory"),
        ("250.01", "E11.65", "diabetes"),
        ("820", "S72.001A", "injury"),
        ("584", "N17.9", "genitourinary"),
    ],
)
def test_icd9_icd10_and_group_give_the_same_prediction(
    predictor: ModuleCPredictor, icd9: str, icd10: str, group: str
) -> None:
    ref = predictor.m.reference
    assert diagnosis_group(icd9, None, None, ref["icd9_groups"], ref["icd9_other"])[0] == group
    assert icd10_group(icd10) == group
    a = predictor.predict_one(_rec(diag_1=icd9))
    b = predictor.predict_one(_rec(diag_1=..., diag_1_icd10=icd10))
    c = predictor.predict_one(_rec(diag_1=..., diag_1_group=group))
    assert a["probability"] == b["probability"] == c["probability"]
    assert any("ICD-10" in n for n in b["notes"]) and not any("ICD-10" in n for n in a["notes"])


def test_bad_or_duplicate_diagnosis_is_rejected(predictor: ModuleCPredictor) -> None:
    with pytest.raises(DiagnosisError):
        icd10_group("not-a-code")
    with pytest.raises(InputError):
        predictor.predict_one(_rec(diag_1="ABC"))
    with pytest.raises(ValidationError):
        predictor.predict_one(_rec(diag_1_group="circulatory"))  # diag_1 already given


# ---------------------------------------------------------------- categories / eligibility
def test_ids_and_descriptions_are_equivalent(predictor: ModuleCPredictor) -> None:
    a = predictor.predict_one(BASE)
    b = predictor.predict_one(
        _rec(
            admission_type="Emergency",
            discharge_disposition="Discharged to home",
            admission_source="Emergency Room",
        )
    )
    assert a["probability"] == b["probability"]
    with pytest.raises(InputError):
        predictor.predict_one(_rec(admission_type=99))
    with pytest.raises(InputError):
        predictor.predict_one(_rec(payer_code="ZZ"))


@pytest.mark.parametrize("value", [11, 13, 14, 19, 20, 21, "Expired", "Hospice / home"])
def test_death_or_hospice_discharge_is_not_applicable(
    predictor: ModuleCPredictor, value: int | str
) -> None:
    out = predictor.predict_one(_rec(discharge_disposition=value))
    assert out["status"] == "not_applicable" and out["probability"] is None


@pytest.mark.parametrize(
    "drop",
    [
        "age_band",
        "admission_type",
        "discharge_disposition",
        "time_in_hospital",
        "number_inpatient",
        "num_medications",
        "diag_1",
    ],
)
def test_missing_core_field_is_insufficient_data(predictor: ModuleCPredictor, drop: str) -> None:
    out = predictor.predict_one(_rec(**{drop: ...}))
    assert out["status"] == "insufficient_data" and out["probability"] is None


def test_age_years_and_optional_fields(predictor: ModuleCPredictor) -> None:
    a = predictor.predict_one(BASE)
    b = predictor.predict_one(_rec(age_band=..., age_years=74))
    assert a["probability"] == b["probability"]
    c = predictor.predict_one(_rec(payer_code=..., A1Cresult=...))
    assert c["status"] == "ok" and {"payer_code", "A1Cresult"} <= set(c["missing_optional_fields"])
    with pytest.raises(ValidationError):
        predictor.predict_one(_rec(age_band="[75-85)"))
    with pytest.raises(ValidationError):
        predictor.predict_one(_rec(n_meds_up=2))  # up + down != changed


# ---------------------------------------------------------------- batch
def test_batch_with_mixed_rows(predictor: ModuleCPredictor, tmp_path: Path) -> None:
    rows = [
        _rec(patient_id="ok"),
        _rec(patient_id="hospice", discharge_disposition=13),
        _rec(patient_id="short", num_medications=...),
        _rec(patient_id="schema", time_in_hospital=40),
        _rec(patient_id="payer", payer_code="ZZ"),
        _rec(patient_id="icd10", diag_1=..., diag_1_icd10="I50.9"),
        _rec(patient_id="text", admission_type="NULL", A1Cresult="None"),
    ]
    df = pd.DataFrame(rows)
    df["unused"] = 1
    path = tmp_path / "batch.csv"
    df.to_csv(path, index=False)  # diag_1 "428" is read back as a number
    res = predictor.predict_batch(path)
    status = dict(zip(res.results["patient_id"], res.results["status"], strict=True))
    assert status == {
        "ok": "ok",
        "hospice": "not_applicable",
        "short": "insufficient_data",
        "schema": "invalid",
        "payer": "invalid",
        "icd10": "ok",
        "text": "ok",
    }
    assert [e["row"] for e in res.errors] == [4, 5]
    assert res.summary["ignored_columns"] == ["unused"]
    p = res.results.set_index("patient_id")["probability"]
    assert p["ok"] == p["icd10"] == predictor.predict_one(BASE)["probability"]
    # "None" (lab not done) and "NULL" (an IDS description) are categories, not blank cells
    text = _rec(admission_type="NULL", A1Cresult="None")
    assert p["text"] == predictor.predict_one(text)["probability"]


def _friendly(row: pd.Series) -> dict[str, Any]:
    def cat(v: Any) -> Any:
        return None if pd.isna(v) or v == "Missing" else str(v)

    rec: dict[str, Any] = {
        "age_band": AGE_BANDS[int(row["age_ordinal"])],
        "gender": cat(row["gender"]),
        "race": cat(row["race"]),
        "admission_type": str(row["admission_type"]),
        "discharge_disposition": str(row["discharge_disposition"]),
        "admission_source": str(row["admission_source"]),
        "payer_code": cat(row["payer_code"]),
        "medical_specialty": cat(row["medical_specialty"]),
        "medication_changed": row["change"] == "Ch",
        "on_diabetes_medication": row["diabetesMed"] == "Yes",
    }
    for c in (
        "time_in_hospital",
        "num_lab_procedures",
        "num_procedures",
        "num_medications",
        "number_outpatient",
        "number_emergency",
        "number_inpatient",
        "number_diagnoses",
        "n_meds_used",
        "n_meds_changed",
        "n_meds_up",
        "n_meds_down",
    ):
        rec[c] = int(row[c])
    for c in ("max_glu_serum", "A1Cresult", "insulin", "metformin"):
        rec[c] = str(row[c])
    for k in (1, 2, 3):
        rec[f"diag_{k}_group"] = cat(row[f"diag_{k}_group"])
    return rec


def test_predictor_equals_scoring_the_stored_features(
    predictor: ModuleCPredictor, project: Path
) -> None:
    cfg = load_data_config(load_training_config())
    val = load_split("val", cfg, project).head(200)
    direct = predictor.m.model.predict_proba(val[predictor.m.features])[:, 1]
    res = predictor.predict_batch(pd.DataFrame([_friendly(r) for _, r in val.iterrows()]))
    assert (res.results["status"] == "ok").all(), res.errors[:3]
    np.testing.assert_allclose(res.results["probability"].to_numpy(float), direct, atol=5e-5)


@pytest.mark.parametrize("suffix", [".csv", ".xlsx"])
def test_batch_file_keeps_text_categories_and_ids(
    predictor: ModuleCPredictor, tmp_path: Path, suffix: str
) -> None:
    """Shared safe reader: "None" / "NULL" categories and an ID "NA" survive CSV and Excel."""
    rows = [
        _rec(patient_id="NA", admission_type="NULL", max_glu_serum="None", A1Cresult="None"),
        _rec(patient_id="None", payer_code="NA"),  # "NA" is a blank marker -> payer missing
    ]
    path = tmp_path / f"in{suffix}"
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False) if suffix == ".csv" else df.to_excel(path, index=False)
    res = predictor.predict_batch(path).results
    assert list(res["patient_id"]) == ["NA", "None"]
    assert list(res["status"]) == ["ok", "ok"]
    assert res.loc[0, "probability"] == predictor.predict_one(rows[0])["probability"]
    assert res.loc[1, "probability"] == predictor.predict_one(_rec(payer_code=...))["probability"]
