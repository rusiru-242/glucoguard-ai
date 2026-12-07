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
    for fid in [*layout["derived"], *layout["routing"], *layout["eligibility"]]:
        assert fid in known, fid


@pytest.mark.requires_models
def test_every_field_is_classified_and_none_is_unused() -> None:
    from backend.app.services.form_fields import audit

    rows = audit(ROOT)
    assert len(rows) == sum(len(v) for v in SECTIONS.values()) + len(ENCOUNTER_FIELDS)
    assert {r["form"] for r in rows} <= {"required", "more", "derived"}
    by_id = {r["id"]: r for r in rows}
    # every core field of every module is asked first, never derived away
    for r in rows:
        if r["form"] != "derived" and any(v.startswith("core") for v in r["roles"].values()):
            assert r["form"] == "required", r["id"]
    for fid in (
        "demographics.age_years",
        "measurements.systolic_bp",
        "labs.hba1c",
        "diabetes.age_at_diagnosis",
        "hospital_encounter.number_inpatient",
        "hospital_encounter.diag_1",
    ):
        assert by_id[fid]["form"] == "required", fid
    assert by_id["measurements.bmi"]["form"] == "derived"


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
