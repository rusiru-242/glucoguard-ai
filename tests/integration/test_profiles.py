"""Combined A+B+C report over a matrix of patient profiles, with the real models.

Each profile states the status every module must return; explanations must appear exactly for
``ok`` results (Module B: per complication).
"""

from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.schemas import examples as ex

pytestmark = pytest.mark.requires_models
URL = "/api/v1/predict/combined"

ENCOUNTER = ex.COMBINED["hospital_encounter"]
DIAGNOSED = {k: v for k, v in ex.COMBINED.items() if k != "hospital_encounter"}
UNDIAGNOSED = ex.COMBINED_UNDIAGNOSED


def _with(base: dict[str, Any], **sections: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for name, values in sections.items():
        out[name] = {**out.get(name, {}), **values}
    return out


def _without(base: dict[str, Any], section: str, *fields: str) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for f in fields:
        out.get(section, {}).pop(f, None)
    return out


# name -> (request, expected status per module; None = module not in the response)
PROFILES: dict[str, tuple[dict[str, Any], dict[str, str | None]]] = {
    "undiagnosed adult": (
        UNDIAGNOSED,
        {"early_detection": "ok", "complications": "not_applicable", "readmission": None},
    ),
    "diagnosed patient": (
        DIAGNOSED,
        {"early_detection": "not_applicable", "complications": "ok", "readmission": None},
    ),
    "diagnosed + encounter": (
        ex.COMBINED,
        {"early_detection": "not_applicable", "complications": "ok", "readmission": "ok"},
    ),
    "undiagnosed + encounter": (
        {**UNDIAGNOSED, "hospital_encounter": ENCOUNTER},
        {"early_detection": "ok", "complications": "not_applicable", "readmission": "ok"},
    ),
    "under 20": (
        _with(UNDIAGNOSED, demographics={"age_years": 17}),
        {
            "early_detection": "not_applicable",
            "complications": "not_applicable",
            "readmission": None,
        },
    ),
    "pregnant": (
        _with(UNDIAGNOSED, demographics={"sex": "female", "pregnant": True}),
        {
            "early_detection": "not_applicable",
            "complications": "not_applicable",
            "readmission": None,
        },
    ),
    "undiagnosed, missing core fields": (
        _without(UNDIAGNOSED, "measurements", "systolic_bp", "diastolic_bp"),
        {
            "early_detection": "insufficient_data",
            "complications": "not_applicable",
            "readmission": None,
        },
    ),
    "diagnosed, missing core fields": (
        {
            "patient_id": "p-missing",
            "demographics": {"age_years": 60},
            "diabetes": {"diagnosed_diabetes": True},
        },
        {
            "early_detection": "not_applicable",
            "complications": "insufficient_data",
            "readmission": None,
        },
    ),
    "encounter missing core fields": (
        {
            **DIAGNOSED,
            "hospital_encounter": {
                k: v for k, v in ENCOUNTER.items() if k not in ("num_medications", "diag_1")
            },
        },
        {
            "early_detection": "not_applicable",
            "complications": "ok",
            "readmission": "insufficient_data",
        },
    ),
    "invalid value in one module only": (
        _with(UNDIAGNOSED, labs={"creatinine": 50}),  # A-only field, range 0.1-20
        {"early_detection": "invalid", "complications": "not_applicable", "readmission": None},
    ),
    "invalid shared value": (
        _with(UNDIAGNOSED, measurements={"bmi": 95}),  # range-checked by A and B schemas
        {"early_detection": "invalid", "complications": "invalid", "readmission": None},
    ),
    "invalid encounter, valid A": (
        {**UNDIAGNOSED, "hospital_encounter": {**ENCOUNTER, "time_in_hospital": 400}},
        {"early_detection": "ok", "complications": "not_applicable", "readmission": "invalid"},
    ),
}


def _explanation_ok(name: str, module: str, res: dict[str, Any]) -> None:
    parts = list(res.get("complications", {}).values()) if module == "complications" else [res]
    for part in parts:
        has = bool(part.get("explanation"))
        assert has == (part["status"] == "ok"), (name, module, part["status"])


@pytest.mark.parametrize("name", list(PROFILES))
def test_profile(real_client: TestClient, name: str) -> None:
    body, expected = PROFILES[name]
    r = real_client.post(URL, json=body)
    assert r.status_code == 200, r.text[:400]
    data = r.json()
    assert "not a clinical diagnosis" in data["disclaimer"].lower()
    for module, status in expected.items():
        res = data["modules"].get(module)
        if status is None:
            assert res is None or res["status"] == "not_applicable", (name, module, res)
            continue
        assert res is not None, (name, module)
        assert res["status"] == status, (name, module, res["status"], res.get("reasons"))
        _explanation_ok(name, module, res)
        if status in ("not_applicable", "insufficient_data", "invalid"):
            assert "probability" not in res or res["probability"] is None
            parts = list(res.get("complications", {}).values()) or [res]
            assert all(p.get("reasons") or p.get("field_errors") for p in parts), (name, module)


def test_explain_false_has_no_explanations(real_client: TestClient) -> None:
    r = real_client.post(URL, json=ex.COMBINED, params={"explain": "false"})
    assert r.status_code == 200
    for module, res in r.json()["modules"].items():
        parts = list(res.get("complications", {}).values()) if module == "complications" else [res]
        assert not any(p.get("explanation") for p in parts), module


def test_malformed_combined_request_is_422(real_client: TestClient) -> None:
    r = real_client.post(URL, json={"demographics": "not an object"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
