"""Build demo_data/super_cases.json: the example patients P1-P5 with their verified outputs.

    python scripts/build_super_cases.py           # write
    python scripts/build_super_cases.py --check   # exit 1 if the committed file differs

Reads the fictional inputs in demo_data/super_cases.yaml and, per case:

- ``input``: the values in form order (configs/form_layout.yaml), so the file lists fields as
  the form does;
- ``request``: the combined request the form sends for them (same rules as
  frontend/src/lib/payload.ts toCombinedInput; frontend/src/lib/layout.test.ts checks the form
  builds exactly this request from ``input``);
- ``expected``: the projected outputs of ``POST /api/v1/predict/combined?explain=true`` with the
  real models (status, probability, category, flags, top factors), run in-process on SQLite.

The full responses go to frontend/src/test/fixtures/super_case_results.json, so the report's
Vitest tests render exactly what the API returns for P1-P5 (fictional inputs only).

Needs the real models. Nothing is written to a database outside a temporary folder.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import tempfile  # noqa: E402
from typing import Any  # noqa: E402

import yaml  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas.combined import SECTIONS  # noqa: E402
from backend.app.services import form_layout  # noqa: E402
from modules.hospital_outcome.prediction.diagnosis import _ICD9  # noqa: E402
from tests.integration.inputs import project  # noqa: E402

SOURCE = Path("demo_data") / "super_cases.yaml"
OUT = Path("demo_data") / "super_cases.json"
RESULTS = Path("frontend") / "src" / "test" / "fixtures" / "super_case_results.json"
ENC = form_layout.ENC


def visible(item: form_layout.Item, values: dict[str, Any], research: bool = False) -> bool:
    """Shown (and sent) by the form (Research view off unless ``research``)."""
    if item.research and not research:
        return False
    if item.toggle and not any(k.startswith(f"{ENC}.") for k in values):
        return False
    cond = item.show_if
    return not cond or values.get(cond["field"]) == cond["equals"]


def ordered_input(layout: form_layout.Layout, values: dict[str, Any]) -> dict[str, Any]:
    order = form_layout.input_order(layout)
    unknown = [k for k in values if k not in order]
    if unknown:
        raise SystemExit(f"not form inputs: {unknown}")
    by_id = {it.id: it for it in layout.items if it.kind != "auto"}
    for k in values:
        it = by_id.get(k)
        if it is not None and not visible(it, values, research=True):
            raise SystemExit(f"{k} would be hidden by the form, so it cannot be an input")
    return {k: values[k] for k in order if k in values}


def request(
    layout: form_layout.Layout, values: dict[str, Any], research: bool = False
) -> dict[str, Any]:
    """What the form sends (frontend/src/lib/payload.ts toCombinedInput); Research-view-only
    inputs only with ``research``."""
    hidden = {it.id for it in layout.items if it.research and not research}
    values = {k: v for k, v in values.items() if k not in hidden}
    body: dict[str, Any] = {}
    if "patient_id" in values:
        body["patient_id"] = values["patient_id"]
    sections: dict[str, dict[str, Any]] = {s: {} for s in [*SECTIONS, ENC]}
    for k, v in values.items():
        if k == "patient_id" or k.startswith(form_layout.MED_PREFIX):
            continue
        section, name = k.split(".", 1)
        if name.startswith("diag_") and not _ICD9.match(str(v).strip().upper()):
            name = f"{name}_icd10"
        sections[section][name] = v
    for s in SECTIONS:
        body[s] = sections[s]
    if any(k.startswith(f"{ENC}.") for k in values):
        drugs = [values.get(f"{form_layout.MED_PREFIX}{d}", layout.medication_default)
                 for d in layout.medications]  # fmt: skip
        up, down = drugs.count("Up"), drugs.count("Down")
        used = sum(d != "No" for d in drugs)
        enc = sections[ENC]
        enc.update(
            n_meds_used=used,
            n_meds_changed=up + down,
            n_meds_up=up,
            n_meds_down=down,
            insulin=values.get(f"{form_layout.MED_PREFIX}insulin", layout.medication_default),
            metformin=values.get(f"{form_layout.MED_PREFIX}metformin", layout.medication_default),
            on_diabetes_medication=used > 0,
        )
        if up + down > 0:
            enc["medication_changed"] = True
        body[ENC] = enc
    return body


def build(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(super_cases.json, full responses per case)``."""
    layout = form_layout.load(root)
    src = yaml.safe_load((root / SOURCE).read_text(encoding="utf-8"))
    cases = []
    responses: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp, 'cases.db').as_posix()}",
            database_url_direct=None,
            api_key=None,
            job_executor="thread",
            jobs_dir=Path(tmp) / "jobs",
            rate_limit_enabled=False,
            project_root=root,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            for case in src["cases"]:
                values = ordered_input(layout, case["input"])
                body = request(layout, values)
                # strict=true, as the form sends it: every required input must be there
                r = client.post(
                    "/api/v1/predict/combined",
                    json=body,
                    params={"explain": True, "strict": True},
                )
                if r.status_code != 200:
                    raise SystemExit(f"{case['key']}: {r.json()}")
                if values.get("diabetes.diagnosed_diabetes"):
                    # Research view: the research models' inputs are filled in too
                    research = request(layout, values, research=True)
                    flat = {k: v for s in SECTIONS for k, v in research[s].items()}
                    b_fields = app.openapi()["components"]["schemas"]["ModuleBInput"]
                    rb = client.post(
                        "/api/v1/predict/complications",
                        json={k: v for k, v in flat.items() if k in b_fields["properties"]},
                        params={
                            "strict": True,
                            "include_research_models": True,
                            "include_exploratory": True,
                        },
                    )
                    if rb.status_code != 200:
                        raise SystemExit(f"{case['key']} (Research view): {rb.json()}")
                res = r.json()
                responses[case["key"]] = res
                cases.append(
                    {
                        "key": case["key"],
                        "label": case["label"],
                        "description": case["description"],
                        "input": values,
                        "request": body,
                        "expected": {k: project(v) for k, v in res["modules"].items()},
                    }
                )
            versions = res["model_versions"]
    full = {
        "generated_by": "scripts/build_super_cases.py",
        "about": "Full POST /predict/combined?explain=true responses for the fictional P1-P5.",
        "cases": responses,
    }
    return {
        "generated_by": "scripts/build_super_cases.py",
        "about": (
            "Fictional example patients (made-up values, not real people or dataset rows). "
            "input = form values in form order; request = what the form sends; expected = "
            "the real models' outputs for that request. Research prototype, not a clinical "
            "diagnosis tool."
        ),
        "source": SOURCE.as_posix(),
        "model_versions": versions,
        "cases": cases,
    }, full


def _render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cases, full = build(ROOT)
    outputs = {OUT: _render(cases), RESULTS: _render(full)}
    if "--check" in args:
        stale = []
        for rel, text in outputs.items():
            path = ROOT / rel
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current.replace("\r\n", "\n") != text:
                stale.append(rel.as_posix())
        if stale:
            print(f"{', '.join(stale)} differ (run python scripts/build_super_cases.py)")
            return 1
        print(f"{OUT.as_posix()} and {RESULTS.as_posix()} match the models")
        return 0
    for rel, text in outputs.items():
        (ROOT / rel).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {rel.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
