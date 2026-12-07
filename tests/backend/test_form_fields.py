"""Form field audit (backend/app/services/form_fields.py, documentation/form_fields.md)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from backend.app.schemas.combined import ENCOUNTER_FIELDS, SECTIONS
from shared.utilities.paths import get_project_root

ROOT = get_project_root()


def _script() -> ModuleType:
    path = ROOT / "scripts" / "audit_form_fields.py"
    spec = importlib.util.spec_from_file_location("audit_form_fields", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_layout_names_only_combined_request_fields() -> None:
    layout = yaml.safe_load((ROOT / "configs" / "form_layout.yaml").read_text(encoding="utf-8"))
    known = {f"{s}.{n}" for s, names in SECTIONS.items() for n in names} | {
        f"hospital_encounter.{n}" for n in ENCOUNTER_FIELDS
    }
    for fid in [*layout["derived"], *layout["removed"], *layout["routing"], *layout["eligibility"]]:
        assert fid in known, fid


#: core fields the form does not ask -> the asked inputs that give the same information
REPLACED_BY = {
    "measurements.bmi": ["measurements.height_cm", "measurements.weight_kg"],
    "diabetes.diabetes_duration_years": ["diabetes.age_at_diagnosis"],
    "hospital_encounter.age_band": ["demographics.age_years"],
    "hospital_encounter.age_years": ["demographics.age_years"],
    "hospital_encounter.diag_1_group": ["hospital_encounter.diag_1"],
}


@pytest.mark.requires_models
def test_every_field_is_classified_and_none_is_unused() -> None:
    from backend.app.services.form_fields import audit

    rows = audit(ROOT)
    assert len(rows) == sum(len(v) for v in SECTIONS.values()) + len(ENCOUNTER_FIELDS)
    assert {r["form"] for r in rows} <= {"asked", "research", "derived", "removed"}
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        roles = r["roles"].values()
        # every core field of every module is asked (never research-only); a core field is
        # derived or removed only when the input that replaces it is asked
        if any(v.startswith("core") for v in roles):
            assert r["form"] != "research", r["id"]
            if r["form"] in ("derived", "removed"):
                for alt in REPLACED_BY[r["id"]]:
                    assert by_id[alt]["form"] == "asked", (r["id"], alt)
        # research-only inputs are exactly those no served model reads
        served = any(v != "optional" for v in roles)
        assert (r["form"] == "research") == (r["form"] in ("asked", "research") and not served), r[
            "id"
        ]
    for fid in (
        "demographics.age_years",
        "measurements.systolic_bp",
        "labs.hba1c",
        "diabetes.age_at_diagnosis",
        "hospital_encounter.number_inpatient",
        "hospital_encounter.diag_1",
    ):
        assert by_id[fid]["form"] == "asked", fid
    assert by_id["measurements.bmi"]["form"] == "derived"
    assert by_id["labs.bun"]["form"] == "research"
    assert by_id["hospital_encounter.diag_1_group"]["form"] == "removed"
    assert by_id["hospital_encounter.diag_1_group"]["removed_because"]
    # starred fields are core for a module, or decide routing
    for r in rows:
        if r["place"] and r["place"]["required"]:
            assert r["id"] == "diabetes.diagnosed_diabetes" or any(
                v.startswith("core") for v in r["roles"].values()
            ), r["id"]


@pytest.mark.requires_models
def test_derived_examples_use_the_predictors() -> None:
    from backend.app.services.form_fields import derived_examples

    ex = derived_examples(ROOT)
    first = ex["patients"][0]["expected"]
    assert first["bmi"] == 31.4  # 82.4 / 1.62^2, as the predictors round it
    assert first["age_group"] == "40-59"
    meds = ex["encounters"][0]["expected"]
    assert (meds["n_meds_used"], meds["n_meds_up"], meds["n_meds_down"]) == (3, 1, 1)


@pytest.mark.requires_models
def test_committed_audit_document_is_current() -> None:
    assert _script().main(["--check"]) == 0


def test_audit_document_exists() -> None:
    assert (ROOT / Path("documentation") / "form_fields.md").exists()
