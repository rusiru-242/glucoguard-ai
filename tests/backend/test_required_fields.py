"""Required inputs per module (configs/required_fields.yaml) and the ``strict=true`` option."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.schemas import examples as ex
from backend.app.services import form_layout
from backend.app.services import required_fields as rf
from shared.utilities.paths import get_project_root
from tests.backend.helpers import API

ROOT = get_project_root()
DATA = rf.load(ROOT)


def _script() -> ModuleType:
    path = ROOT / "scripts" / "build_required_fields.py"
    spec = importlib.util.spec_from_file_location("build_required_fields", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_committed_file_is_up_to_date() -> None:
    assert _script().main(["--check"]) == 0


def _model_features(model_dir: str) -> set[str]:
    return set(rf._features(ROOT, model_dir))


def _covers_exactly(models: dict[str, str], reqs: list[dict[str, Any]]) -> None:
    """Every feature of every model is fed by a requirement naming that model, and every
    requirement feeds only features of the models it names."""
    feats = {label: _model_features(d) for label, d in models.items()}
    for label, wanted in feats.items():
        covered = {f for r in reqs if label in r["models"] for f in r["features"]}
        assert wanted <= covered, (label, wanted - covered)
    for r in reqs:
        assert set(r["features"]) <= set().union(*(feats[m] for m in r["models"])), r
    assert set().union(*feats.values()) == {f for r in reqs for f in r["features"]}


@pytest.mark.parametrize("module", ["A", "B", "C"])
def test_required_set_covers_exactly_the_model_features(module: str) -> None:
    mod = DATA["modules"][module]
    _covers_exactly(mod["models"], mod["requirements"])
    # the models are the served ones (kidney = the reduced model without BUN / uric acid)
    assert mod["models"] == rf.SERVED[module]


def test_research_models_add_only_their_own_inputs() -> None:
    res = DATA["research"]["B"]
    _covers_exactly(res["models"], res["requirements"])
    assert res["extra_form_inputs"] == ["labs.uric_acid", "labs.bun", "history.history_of_cvd"]
    assert "labs.bun" not in DATA["modules"]["B"]["form_inputs"]


def test_form_inputs_are_asked_on_the_form_and_derived_ones_come_from_their_sources() -> None:
    layout = form_layout.load(ROOT)
    asked = {it.id: it for it in layout.items if it.kind in ("field", "diagnosis")}
    for module, mod in DATA["modules"].items():
        for fid in mod["form_inputs"]:
            assert fid in asked, (module, fid)
            assert not asked[fid].research, (module, fid)  # research inputs only with the view
    a = DATA["modules"]["A"]["form_inputs"]
    # BMI and waist-to-height ratio -> height, weight and waist; non-HDL -> both cholesterols
    assert {"measurements.height_cm", "measurements.weight_kg", "measurements.waist_cm"} <= set(a)
    assert {"labs.total_cholesterol", "labs.hdl_cholesterol"} <= set(a)
    b = DATA["modules"]["B"]["form_inputs"]
    assert "diabetes.age_at_diagnosis" in b  # years since diagnosis
    assert {"diabetes.taking_insulin", "diabetes.taking_diabetes_pills"} <= set(b)
    c = DATA["modules"]["C"]["form_inputs"]
    assert {"demographics.age_years", "demographics.sex", "demographics.race_ethnicity"} <= set(c)
    assert [f"hospital_encounter.diag_{k}" for k in (1, 2, 3)] == [f for f in c if "diag_" in f]
    # the medication summary comes from the drug list (default "No"): no form input of its own
    meds = [r for r in DATA["modules"]["C"]["requirements"] if r["form"] == []]
    assert {r["api"][0][0] for r in meds} == {
        "insulin",
        "metformin",
        "n_meds_used",
        "n_meds_changed",
        "n_meds_up",
        "n_meds_down",
        "on_diabetes_medication",
    }


def test_skip_rules_follow_the_predictors() -> None:
    skips = {
        r["form"][0]: r["skip_if"] for r in DATA["modules"]["A"]["requirements"] if r.get("skip_if")
    }
    assert skips == {
        "history.on_bp_medication": {"field": "history.told_high_bp", "equals": False},
        "history.drinks_per_day": {"field": "history.drank_alcohol_past_year", "equals": False},
    }


# ------------------------------------------------------------------------ strict API
def _post(client: TestClient, path: str, body: dict[str, Any], **params: Any) -> Any:
    return client.post(f"{API}/predict/{path}", json=body, params=params)


def _locs(r: Any) -> list[list[str]]:
    assert r.status_code == 422, r.json()
    body = r.json()
    assert body["type"].endswith("required-fields-missing")
    return [e["loc"] for e in body["field_errors"]]


ENDPOINT_EXAMPLES = [
    ("early-detection", ex.EARLY_DETECTION),
    ("complications", ex.COMPLICATIONS),
    ("readmission", ex.READMISSION),
    ("combined", ex.COMBINED),
]


@pytest.mark.parametrize(("path", "body"), ENDPOINT_EXAMPLES)
def test_complete_records_pass_strict_and_strict_false_is_unchanged(
    client: TestClient, path: str, body: dict[str, Any]
) -> None:
    plain = _post(client, path, body)
    off = _post(client, path, body, strict=False)
    on = _post(client, path, body, strict=True)
    assert plain.status_code == off.status_code == on.status_code == 200
    assert plain.json() == off.json() == on.json()


@pytest.mark.parametrize(
    ("path", "body", "drop", "loc"),
    [
        ("early-detection", ex.EARLY_DETECTION, "education", ["education"]),
        ("early-detection", ex.EARLY_DETECTION, "creatinine", ["creatinine"]),
        ("complications", ex.COMPLICATIONS, "waist_cm", ["waist_cm"]),
        ("complications", ex.COMPLICATIONS, "taking_insulin", ["taking_insulin"]),
        ("readmission", ex.READMISSION, "payer_code", ["payer_code"]),
        ("readmission", ex.READMISSION, "num_procedures", ["num_procedures"]),
    ],
)
def test_strict_names_the_missing_field_and_lenient_still_scores(
    client: TestClient, path: str, body: dict[str, Any], drop: str, loc: list[str]
) -> None:
    rec = {k: v for k, v in body.items() if k != drop}
    assert _locs(_post(client, path, rec, strict=True)) == [loc]
    lenient = _post(client, path, rec)
    assert lenient.status_code == 200
    assert lenient.json()["status"] == "ok"


def test_alternatives_are_accepted(client: TestClient) -> None:
    # Module B: BMI or height + weight; age at diagnosis or years since diagnosis
    rec = {k: v for k, v in ex.COMPLICATIONS.items() if k not in ("bmi", "age_at_diagnosis")}
    rec |= {"height_cm": 175, "weight_kg": 95.6, "diabetes_duration_years": 12}
    assert _post(client, "complications", rec, strict=True).status_code == 200
    no_bmi = {k: v for k, v in ex.COMPLICATIONS.items() if k != "bmi"}
    errs = _post(client, "complications", no_bmi, strict=True).json()["field_errors"]
    assert [e["loc"] for e in errs] == [["bmi"]]
    assert "give bmi or height_cm + weight_kg" in errs[0]["msg"]
    # Module C: age band or age in years; diagnosis as ICD-9, ICD-10 or group
    rec_c = {k: v for k, v in ex.READMISSION.items() if k not in ("age_band", "diag_2")}
    rec_c |= {"age_years": 74, "diag_2_icd10": "E11.9"}
    assert _post(client, "readmission", rec_c, strict=True).status_code == 200


def test_skip_rules_in_strict(client: TestClient) -> None:
    rec = {
        k: v
        for k, v in ex.EARLY_DETECTION.items()
        if k not in ("drinks_per_day", "on_bp_medication")
    }
    rec |= {"drank_alcohol_past_year": False, "told_high_bp": False}
    assert _post(client, "early-detection", rec, strict=True).status_code == 200
    rec |= {"drank_alcohol_past_year": True, "told_high_bp": True}
    assert _locs(_post(client, "early-detection", rec, strict=True)) == [
        ["on_bp_medication"],
        ["drinks_per_day"],
    ]


def test_modules_that_do_not_run_require_nothing(client: TestClient) -> None:
    # Module A for a diagnosed person, Module B for an undiagnosed one: not applicable
    assert (
        _post(client, "early-detection", {"age_years": 50, "diagnosed_diabetes": True}, strict=True)
    ).status_code == 200
    r = _post(client, "complications", {"age_years": 50, "diagnosed_diabetes": False}, strict=True)
    assert r.status_code == 200 and r.json()["status"] == "not_applicable"
    # Module C discharged to hospice
    hospice = {**ex.READMISSION, "discharge_disposition": 13, "payer_code": None}
    r = _post(client, "readmission", hospice, strict=True)
    assert r.status_code == 200 and r.json()["status"] == "not_applicable"


def test_research_flags_add_their_inputs(client: TestClient) -> None:
    body = ex.COMPLICATIONS
    assert _post(client, "complications", body, strict=True).status_code == 200
    locs = _locs(_post(client, "complications", body, strict=True, include_research_models=True))
    assert locs == [["uric_acid"], ["bun"]]
    locs = _locs(_post(client, "complications", body, strict=True, include_exploratory=True))
    assert locs == [["history_of_cvd"]]


def test_combined_strict_reports_section_fields_for_the_modules_that_run(
    client: TestClient,
) -> None:
    r = _post(client, "combined", ex.COMBINED_UNDIAGNOSED, strict=True)
    locs = _locs(r)
    # Module A runs (not diagnosed); B does not; C has no encounter
    assert locs == [
        ["demographics", "education"],
        ["demographics", "income_poverty_ratio"],
        ["history", "told_high_bp"],
        ["history", "on_bp_medication"],
        ["labs", "creatinine"],
        ["labs", "uric_acid"],
        ["history", "sedentary_minutes_per_day"],
        ["history", "told_high_cholesterol"],
    ]
    assert all("Module A" in e["msg"] for e in r.json()["field_errors"])
    assert _post(client, "combined", ex.COMBINED_UNDIAGNOSED).status_code == 200
    # encounter fields: age, sex and race come from the demographics when not in the encounter
    body = copy.deepcopy(ex.COMBINED)
    del body["hospital_encounter"]["payer_code"]
    del body["measurements"]["waist_cm"]
    locs = _locs(_post(client, "combined", body, strict=True))
    assert locs == [["measurements", "waist_cm"], ["hospital_encounter", "payer_code"]]
    body = copy.deepcopy(ex.COMBINED)
    del body["demographics"]["race_ethnicity"]
    errs = _post(client, "combined", body, strict=True).json()["field_errors"]
    assert [e["loc"] for e in errs] == [["demographics", "race_ethnicity"]]
    assert "Module B" in errs[0]["msg"] and "Module C" in errs[0]["msg"]


def test_openapi_documents_strict(client: TestClient) -> None:
    spec = client.get(f"{API}/openapi.json").json()
    for path in ("early-detection", "complications", "readmission", "combined"):
        params = spec["paths"][f"{API}/predict/{path}"]["post"]["parameters"]
        strict = next(p for p in params if p["name"] == "strict")
        assert strict["schema"]["default"] is False
    assert json.dumps(spec).count("required-fields-missing") >= 1


# ------------------------------------------------------------------------ batch stays lenient
def _csv(rows: list[dict[str, Any]]) -> bytes:
    import pandas as pd

    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def test_batch_accepts_missing_values_and_counts_rows_missing_required(
    client: TestClient,
) -> None:
    from tests.backend.helpers import run_job

    full = dict(ex.EARLY_DETECTION)
    gap = {k: v for k, v in full.items() if k not in ("education", "creatinine")}
    diagnosed = {"age_years": 50, "diagnosed_diabetes": True}  # not applicable: not counted
    job = run_job(client, "early-detection", _csv([full, gap, gap, diagnosed]), explain="none")
    assert job["counts"] == {"ok": 3, "not_applicable": 1}
    summ = client.get(f"{API}/batch/jobs/{job['job_id']}/summary").json()["summary"]
    assert summ["modules"]["early_detection"]["rows_missing_required"] == 2


def test_combined_batch_counts_per_module(client: TestClient) -> None:
    from backend.app.services.templates import flatten_combined
    from tests.backend.helpers import run_job

    complete = flatten_combined(ex.COMBINED)  # B and C run, complete
    no_payer = {**complete, "encounter_payer_code": None, "waist_cm": None}
    undiagnosed = flatten_combined(ex.COMBINED_UNDIAGNOSED)  # A runs, several inputs missing
    job = run_job(client, "combined", _csv([complete, no_payer, undiagnosed]), explain="none")
    summ = client.get(f"{API}/batch/jobs/{job['job_id']}/summary").json()["summary"]
    got = {k: v["rows_missing_required"] for k, v in summ["modules"].items()}
    assert got == {"early_detection": 1, "complications": 1, "readmission": 1}
