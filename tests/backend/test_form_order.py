"""One order for every list of patient inputs: configs/form_layout.yaml.

Checks demo_data/super_cases.json, the manual test sheet, documentation/form_fields.md and the
frontend's generated copy of the layout against it (the form's DOM order, its Review step and
the report's "Information provided" page are checked in frontend/src/lib/layout.test.ts,
pages/Assess.test.tsx and pages/Report.test.tsx). Also: the example patients' outputs still
match the models, and the layout's leakage / visibility rules.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from backend.app.services import form_layout
from shared.utilities.paths import get_project_root

ROOT = get_project_root()
LAYOUT = form_layout.load(ROOT)
ORDER = form_layout.input_order(LAYOUT)


def _script(name: str) -> ModuleType:
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _in_form_order(ids: list[str]) -> bool:
    pos = [ORDER.index(i) for i in ids]
    return pos == sorted(pos)


def _cases() -> list[dict[str, Any]]:
    data = json.loads((ROOT / "demo_data" / "super_cases.json").read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = data["cases"]
    return cases


# ------------------------------------------------------------------------- the layout itself
def test_layout_places_every_combined_field_once() -> None:
    assert form_layout.check(LAYOUT) == []
    assert len(ORDER) == len(set(ORDER))


def test_layout_steps_follow_the_agreed_order() -> None:
    assert [s["title"] for s in LAYOUT.steps] == [
        "Patient & demographics",
        "Body measurements",
        "Blood pressure",
        "Lab results",
        "Lifestyle & history",
        "Diabetes",
        "Hospital encounter",
    ]
    enc = LAYOUT.steps[-1]
    assert enc["toggle"]["key"] == "encounter"
    assert [g["title"] for g in enc["groups"]] == [
        "Admission",
        "This stay",
        "Prior visits (past year)",
        "Diagnoses",
        "Labs & medications during the stay",
    ]


def test_hba1c_is_shown_and_sent_only_when_diagnosed() -> None:
    """HbA1c defines the Module A label: never collected for an undiagnosed person."""
    item = next(i for i in LAYOUT.items if i.id == "labs.hba1c")
    assert item.step == "diabetes"
    assert item.show_if == {"field": "diabetes.diagnosed_diabetes", "equals": True}


def test_age_band_is_computed_not_asked() -> None:
    assert "hospital_encounter.age_band" not in ORDER
    assert "hospital_encounter.age_band" in LAYOUT.derived
    assert any(i.kind == "auto" and i.id == "age_band" for i in LAYOUT.items)


def test_research_only_inputs_need_research_view() -> None:
    research = {i.id for i in LAYOUT.items if i.research}
    assert research == {"labs.bun", "history.history_of_cvd"}


def test_frontend_copy_of_the_layout_is_current() -> None:
    path = ROOT / "frontend" / "src" / "generated" / "form_layout.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("generated_by")
    assert data == json.loads(json.dumps(form_layout.frontend_copy(LAYOUT)))


# ------------------------------------------------------------------ lists of patient inputs
def test_super_cases_list_inputs_in_form_order() -> None:
    for case in _cases():
        assert _in_form_order(list(case["input"])), case["key"]


def test_super_cases_request_is_what_the_form_sends() -> None:
    builder = _script("build_super_cases")
    for case in _cases():
        assert builder.request(LAYOUT, case["input"]) == case["request"], case["key"]


def test_frontend_copy_of_the_super_cases_is_current() -> None:
    path = ROOT / "frontend" / "src" / "generated" / "super_cases.json"
    copy = json.loads(path.read_text(encoding="utf-8"))
    assert copy["cases"] == _cases()


def test_manual_test_sheet_rows_follow_the_form() -> None:
    sheet = (ROOT / "documentation" / "testing" / "manual_test_sheet.md").read_text(
        encoding="utf-8"
    )
    for case in _cases():
        part = sheet.split(f"### {case['key']} inputs")[1].split("###")[0]
        row = r"^\| \d+ \|[^`\n]*\| `([^`]+)` \|"
        ids = re.findall(row, part, flags=re.M)
        research_heading = f"### {case['key']} Research view inputs"
        research = (
            re.findall(row, sheet.split(research_heading)[1].split("###")[0], flags=re.M)
            if research_heading in sheet
            else []
        )
        # every input of the patient, in form order (Research view inputs in their own table)
        assert ids == [i for i in case["input"] if i not in research], case["key"]
        assert ids == [i for i in ORDER if i in case["input"] and i not in research], case["key"]
        assert research == [i for i in ORDER if i in research], case["key"]
        assert sorted(ids + research) == sorted(case["input"]), case["key"]
        outputs = sheet.split(f"### {case['key']} expected outputs")[1].split("##")[0]
        assert len(re.findall(r"^\| [ABC] · ", outputs, flags=re.M)) == 7, case["key"]
    assert _script("build_manual_test_sheet").main(["--check"]) == 0


def test_field_audit_lists_asked_fields_in_form_order() -> None:
    doc = (ROOT / "documentation" / "form_fields.md").read_text(encoding="utf-8")
    body = doc.split("## Derived (not asked)")[0]
    ids = re.findall(r"^\| \d+ \| `([^`]+)` \|", body, flags=re.M)
    inputs = [i for i in ids if not re.search(r"\.diag_\d_icd10$", i)]  # same input as diag_N
    assert inputs == [i for i in ORDER if i != "patient_id" and "med_" not in i]


# ------------------------------------------------------------------ outputs and code names
@pytest.mark.requires_models
def test_super_cases_outputs_still_match_the_models() -> None:
    assert _script("build_super_cases").main(["--check"]) == 0


def test_icd9_names_use_the_training_grouping() -> None:
    import yaml

    from modules.hospital_outcome.preprocessing.build import icd9_group

    cfg = yaml.safe_load((ROOT / "configs" / "module_c.yaml").read_text(encoding="utf-8"))
    data = json.loads(
        (ROOT / "modules" / "hospital_outcome" / "prediction" / "icd9_codes.json").read_text(
            encoding="utf-8"
        )
    )
    codes = data["codes"]
    assert len({c["code"] for c in codes}) == len(codes)
    for c in codes:
        assert c["name"] and c["source"] in ("cms", "nchs"), c
        assert c["group"] == icd9_group(c["code"], cfg["icd9_groups"], cfg["icd9_other"]), c
    names = {c["code"]: c["name"] for c in codes}
    assert names["428"] == "Heart failure"
    assert names["250.83"].startswith("Diabetes with other specified manifestations")


@pytest.mark.requires_data
def test_icd9_code_list_is_current() -> None:
    target = ROOT / "datasets" / "readmission" / "external" / "icd9"
    if not target.exists():
        pytest.skip("ICD-9 source files not downloaded (python scripts/build_icd9_codes.py)")
    assert _script("build_icd9_codes").main(["--check"]) == 0


def test_super_cases_are_fictional_and_labelled() -> None:
    data = json.loads((ROOT / "demo_data" / "super_cases.json").read_text(encoding="utf-8"))
    assert "Fictional" in data["about"]
    assert [c["key"] for c in data["cases"]] == ["P1", "P2", "P3", "P4", "P5"]
    assert Path(data["source"]) == Path("demo_data") / "super_cases.yaml"
