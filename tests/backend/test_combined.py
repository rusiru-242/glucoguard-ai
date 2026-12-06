"""Combined A+B+C endpoint: routing, per-module status, golden module outputs, field mapping."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.schemas import examples as ex
from backend.app.schemas.combined import CombinedInput
from backend.app.services.combined import (
    NO_ENCOUNTER_REASON,
    module_a_record,
    module_b_record,
    module_c_record,
)
from backend.app.services.jsonsafe import plain
from backend.app.services.registry import ModelRegistry
from tests.backend.helpers import API


def _post(client: TestClient, body: dict[str, Any], **params: Any) -> dict[str, Any]:
    r = client.post(f"{API}/predict/combined", json=body, params=params)
    assert r.status_code == 200, r.json()
    return r.json()


@pytest.mark.parametrize("explain", [True, False])
@pytest.mark.parametrize("case", ["COMBINED", "COMBINED_UNDIAGNOSED"])
def test_golden_module_outputs(
    client: TestClient, registry: ModelRegistry, case: str, explain: bool
) -> None:
    body = getattr(ex, case)
    out = _post(client, body, explain=explain)
    flat = CombinedInput.model_validate(copy.deepcopy(body)).flat()
    mods = out["modules"]
    assert mods["early_detection"] == plain(
        registry.a.predict_one(module_a_record(flat), explain=explain)
    )
    assert mods["complications"] == plain(
        registry.b.predict_one(module_b_record(flat), explain=explain)
    )
    c_rec = module_c_record(flat)
    if c_rec is None:
        assert mods["readmission"]["status"] == "not_applicable"
        assert mods["readmission"]["reasons"] == [NO_ENCOUNTER_REASON]
    else:
        assert mods["readmission"] == plain(registry.c.predict_one(c_rec, explain=explain))
    assert out["patient_id"] == body["patient_id"]
    assert "Research prototype" in out["disclaimer"]


def test_routing_diagnosed_with_encounter(client: TestClient, registry: ModelRegistry) -> None:
    out = _post(client, ex.COMBINED)
    mods = out["modules"]
    assert mods["early_detection"]["status"] == "not_applicable"  # diagnosed -> A not eligible
    assert mods["complications"]["status"] == "ok"
    assert mods["readmission"]["status"] == "ok"
    assert out["model_versions"] == {
        **registry.versions("A"),
        **registry.versions("B"),
        **registry.versions("C"),
    }


def test_routing_undiagnosed_without_encounter(client: TestClient, registry: ModelRegistry) -> None:
    out = _post(client, ex.COMBINED_UNDIAGNOSED)
    mods = out["modules"]
    assert mods["early_detection"]["status"] == "ok"
    assert mods["complications"]["status"] == "not_applicable"
    assert mods["readmission"]["status"] == "not_applicable"
    assert not any(k.startswith("module_c") for k in out["model_versions"])
    assert set(out["model_versions"]) == set(registry.versions("A")) | set(registry.versions("B"))


def test_one_invalid_module_never_blocks_another(client: TestClient) -> None:
    bad_enc = copy.deepcopy(ex.COMBINED)
    bad_enc["hospital_encounter"]["time_in_hospital"] = 99
    mods = _post(client, bad_enc)["modules"]
    assert mods["readmission"]["status"] == "invalid"
    assert mods["readmission"]["field_errors"][0]["loc"] == [
        "hospital_encounter",
        "time_in_hospital",
    ]
    assert mods["complications"]["status"] == "ok"

    bad_bp = copy.deepcopy(ex.COMBINED)
    bad_bp["measurements"]["diastolic_bp"] = 250
    mods = _post(client, bad_bp)["modules"]
    assert mods["complications"]["status"] == "invalid"
    assert ["measurements", "diastolic_bp"] in [
        e["loc"] for e in mods["complications"]["field_errors"]
    ]
    assert mods["readmission"]["status"] == "ok"


def test_empty_patient(client: TestClient) -> None:
    mods = _post(client, {})["modules"]
    assert mods["early_detection"]["status"] in {"insufficient_data", "not_applicable"}
    assert mods["readmission"]["status"] == "not_applicable"


def test_unknown_field_is_rejected(client: TestClient) -> None:
    r = client.post(f"{API}/predict/combined", json={"demographics": {"shoe_size": 9}})
    assert r.status_code == 422
    assert r.json()["field_errors"][0]["loc"][:2] == ["demographics", "shoe_size"]


def test_c_defaults_come_from_demographics() -> None:
    flat = CombinedInput.model_validate(copy.deepcopy(ex.COMBINED)).flat()
    rec = module_c_record(flat)
    assert rec is not None
    assert rec["age_years"] == 67 and rec["gender"] == "Female" and rec["race"] == "Caucasian"
    assert rec["patient_id"] == "demo-combined-001"
    enc_given = copy.deepcopy(ex.COMBINED)
    enc_given["hospital_encounter"] |= {"gender": "Male", "race": "Other", "age_band": "[70-80)"}
    rec2 = module_c_record(CombinedInput.model_validate(enc_given).flat())
    assert rec2 is not None
    assert (rec2["gender"], rec2["race"], rec2["age_years"]) == ("Male", "Other", None)


@pytest.mark.parametrize(
    "insulin,pills,expected", [(True, False, True), (False, False, False), (None, None, None)]
)
def test_a_medication_is_derived(insulin: Any, pills: Any, expected: Any) -> None:
    flat = {"taking_insulin": insulin, "taking_diabetes_pills": pills}
    assert module_a_record(flat)["taking_diabetes_medication"] is expected
