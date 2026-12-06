"""Golden tests: the API returns exactly the predictor output (plus model_versions)."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.schemas import examples as ex
from backend.app.services.jsonsafe import plain
from backend.app.services.registry import ModelRegistry
from tests.backend.helpers import API

A_CASES = {
    "ok": ex.EARLY_DETECTION,
    "minimal": {"age_years": 45, "sex": "male", "bmi": 27, "systolic_bp": 120},
    "not_applicable": {**ex.EARLY_DETECTION, "diagnosed_diabetes": True},
    "insufficient": {**ex.EARLY_DETECTION, "systolic_bp": None},
    "over_80": {**ex.EARLY_DETECTION, "age_years": 91},
}
B_CASES = {
    "ok": ex.COMPLICATIONS,
    "no_hba1c": {**ex.COMPLICATIONS, "hba1c": None},
    "not_diagnosed": {**ex.COMPLICATIONS, "diagnosed_diabetes": False},
    "duration": {
        **{k: v for k, v in ex.COMPLICATIONS.items() if k != "age_at_diagnosis"},
        "diabetes_duration_years": 7,
    },
}
C_CASES = {
    "ok": ex.READMISSION,
    "hospice": {**ex.READMISSION, "discharge_disposition": 13},
    "no_diag": {**ex.READMISSION, "diag_1": None},
    "icd10": {
        **{k: v for k, v in ex.READMISSION.items() if k != "diag_1"},
        "diag_1_icd10": "I50.9",
    },
    "descriptions": {
        **ex.READMISSION,
        "admission_type": "Emergency",
        "admission_source": "Emergency Room",
    },
}


def _check(body: dict[str, Any], expected: dict[str, Any], versions: dict[str, str]) -> None:
    assert body.pop("model_versions") == versions
    assert body == plain(expected)
    assert "Research prototype" in body["disclaimer"]


@pytest.mark.parametrize("explain", [True, False])
@pytest.mark.parametrize("case", list(A_CASES))
def test_module_a_golden(
    client: TestClient, registry: ModelRegistry, case: str, explain: bool
) -> None:
    rec = A_CASES[case]
    r = client.post(f"{API}/predict/early-detection", json=rec, params={"explain": explain})
    assert r.status_code == 200
    _check(
        r.json(),
        registry.a.predict_one(copy.deepcopy(rec), explain=explain),
        registry.versions("A"),
    )


@pytest.mark.parametrize(
    "flags",
    [{}, {"include_exploratory": True}, {"include_research_models": True}, {"explain": False}],
)
@pytest.mark.parametrize("case", list(B_CASES))
def test_module_b_golden(
    client: TestClient, registry: ModelRegistry, case: str, flags: dict
) -> None:
    rec = B_CASES[case]
    r = client.post(f"{API}/predict/complications", json=rec, params=flags)
    assert r.status_code == 200
    expected = registry.b.predict_one(
        copy.deepcopy(rec),
        include_exploratory=flags.get("include_exploratory", False),
        explain=flags.get("explain", True),
        include_research_models=flags.get("include_research_models", False),
    )
    versions = registry.versions(
        "B", flags.get("include_research_models", False), flags.get("include_exploratory", False)
    )
    _check(r.json(), expected, versions)


def test_module_b_research_kidney_only_on_request(client: TestClient) -> None:
    plain_ = client.post(f"{API}/predict/complications", json=ex.COMPLICATIONS).json()
    assert "kidney_full" not in plain_["complications"]
    assert "module_b.kidney" not in plain_["model_versions"]
    research = client.post(
        f"{API}/predict/complications",
        json=ex.COMPLICATIONS,
        params={"include_research_models": True},
    ).json()
    assert research["complications"]["kidney_full"]["research_model"] is True
    assert "module_b.kidney" in research["model_versions"]


@pytest.mark.parametrize("explain", [True, False])
@pytest.mark.parametrize("case", list(C_CASES))
def test_module_c_golden(
    client: TestClient, registry: ModelRegistry, case: str, explain: bool
) -> None:
    rec = C_CASES[case]
    r = client.post(f"{API}/predict/readmission", json=rec, params={"explain": explain})
    assert r.status_code == 200
    _check(
        r.json(),
        registry.c.predict_one(copy.deepcopy(rec), explain=explain),
        registry.versions("C"),
    )


def test_explain_is_on_by_default(client: TestClient) -> None:
    body = client.post(f"{API}/predict/early-detection", json=ex.EARLY_DETECTION).json()
    assert body["status"] == "ok" and "explanation" in body and "lab_test_explanation" in body
    assert body["explanation"]["schema_version"] == "1.1"


@pytest.mark.parametrize(
    "path,body",
    [
        ("early-detection", {**ex.EARLY_DETECTION, "diastolic_bp": 200}),
        ("early-detection", {**ex.EARLY_DETECTION, "unknown_field": 1}),
        ("complications", {**ex.COMPLICATIONS, "age_at_diagnosis": 90}),
        ("readmission", {**ex.READMISSION, "time_in_hospital": 30}),
        ("readmission", {**ex.READMISSION, "medical_specialty": "Dentistry"}),
        ("readmission", {**ex.READMISSION, "admission_type": 999}),
    ],
)
def test_invalid_input_is_422_with_field_errors(client: TestClient, path: str, body: dict) -> None:
    r = client.post(f"{API}/predict/{path}", json=body)
    assert r.status_code == 422
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["field_errors"]
