"""Write documentation/testing/manual_test_sheet.md: P1-P5, every input and expected output.

    python scripts/build_manual_test_sheet.py           # write
    python scripts/build_manual_test_sheet.py --check   # exit 1 if the committed file is stale

Per example patient (demo_data/super_cases.json, scripts/build_super_cases.py): every input in
configs/form_layout.yaml order (backend/app/services/form_layout.py input_order) with the label,
readable value and unit the form and the report's "Information provided" page show, then every
expected output (status, probability to 1 dp, category, flags, top 3 factors each way), with
empty "Actual" and "Pass?" columns for manual testing.

Labels, values and units are read from the files the frontend builds its form from
(frontend/openapi.json, frontend/src/generated/*.json, written by
scripts/export_frontend_meta.py), with the frontend's rules (src/lib/fields.ts, src/lib/layout.ts);
the Vitest test src/pages/ManualSheet.test.tsx checks the sheet against the rendered report. No
models needed.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import re  # noqa: E402
from typing import Any  # noqa: E402

from backend.app.services import form_layout  # noqa: E402
from backend.app.services import required_fields as rf  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402

OUT = Path("documentation") / "testing" / "manual_test_sheet.md"
CASES = Path("demo_data") / "super_cases.json"
GENERATED = Path("frontend") / "src" / "generated"
OPENAPI = Path("frontend") / "openapi.json"
# the full combined responses of the same run (scripts/build_super_cases.py): super_cases.json
# keeps probabilities to 4 decimals, and rounding those again could differ from the report
RESULTS = Path("frontend") / "src" / "test" / "fixtures" / "super_case_results.json"

SCHEMA_OF = {"A": "ModuleAInput", "B": "ModuleBInput", "C": "ModuleCInput"}
SECTION_SCHEMA = {
    "demographics": "Demographics",
    "measurements": "Measurements",
    "labs": "Labs",
    "diabetes": "Diabetes",
    "history": "History",
    "hospital_encounter": "HospitalEncounter",
}
PRETTY_UNIT = {"kg/m2": "kg/m²"}
NO_UNIT = {"category", "yes/no", "band", "group", "ID or description", "ratio"}
COMPLICATIONS = ("kidney", "cardiovascular", "eye", "neuropathy")
COMPLICATION_TITLE = {
    "kidney": "Kidney disease indicator",
    "cardiovascular": "Cardiovascular disease",
    "eye": "Eye (retinopathy)",
    "neuropathy": "Neuropathy",
}


class Fields:
    """The form's field labels, units and option texts (frontend src/lib/fields.ts)."""

    def __init__(self, root: Path) -> None:
        def load(p: Path) -> Any:
            return json.loads((root / p).read_text(encoding="utf-8"))

        self.schemas = load(OPENAPI)["components"]["schemas"]
        self.features = load(GENERATED / "feature_display.json")["features"]
        self.dictionary = load(GENERATED / "data_dictionary.json")["combined"]
        icd = load(GENERATED / "icd9_codes.json")
        self.icd9 = {c["code"]: c for c in icd["codes"]}
        self.icd9_re = re.compile(icd["icd9_pattern"])
        self.icd10_re = re.compile(icd["icd10_pattern"])
        self.icd10_note = icd["icd10_note"]

    @staticmethod
    def _flat(p: dict[str, Any]) -> dict[str, Any]:
        out = dict(p)
        for alt in p.get("anyOf", []):
            if alt.get("type") and alt["type"] != "null" and "type" not in out:
                out["type"] = alt["type"]
            if alt.get("enum") and "enum" not in out:
                out["enum"] = alt["enum"]
        return out

    def field(self, fid: str) -> dict[str, Any]:
        section, name = fid.split(".", 1)
        enc = section == "hospital_encounter"
        modules = [
            m
            for m in ("A", "B", "C")
            if (enc if m == "C" else not enc and name in self.schemas[SCHEMA_OF[m]]["properties"])
        ]
        section_prop = self.schemas[SECTION_SCHEMA[section]]["properties"][name]
        src = self._flat(
            (self.schemas[SCHEMA_OF[modules[0]]]["properties"].get(name) if modules else None)
            or section_prop
        )
        column = f"encounter_{name}" if enc else name
        row = next((r for r in self.dictionary if r["column"] == column), None)
        types = [
            a.get("type", "") for a in section_prop.get("anyOf", [section_prop])
        ]  # fmt: skip
        types = [t for t in types if t and t != "null"]
        key = src.get("nhanes") or src.get("column")
        feat = self.features.get(key, {}) if key else {}
        kind, options = "text", {}
        if "integer" in types and "string" in types:
            kind = "coded"
            for m in re.finditer(
                r"(\d+) = (.*?)(?=, \d+ = |$)", (row or {}).get("allowed_values") or ""
            ):
                options[m.group(1)] = m.group(2)  # fmt: skip
        elif src.get("enum"):
            kind = "enum"
            options = {v: self._option(feat, v) for v in src["enum"]}
        elif "boolean" in types:
            kind = "boolean"
        elif "integer" in types:
            kind = "integer"
        elif "number" in types:
            kind = "number"
        elif row and row.get("allowed_values"):
            kind = "enum"
            options = {v: self._option(feat, v) for v in row["allowed_values"].split(", ")}
        if feat.get("name"):
            label = feat["name"]
        elif src.get("description"):
            label = src["description"]
        else:
            label = name.replace("_", " ").capitalize()
        raw_unit = src.get("unit")
        unit = None
        if kind in ("number", "integer"):
            unit = feat.get("unit") or (
                PRETTY_UNIT.get(raw_unit, raw_unit)
                if raw_unit and raw_unit not in NO_UNIT
                else None
            )
        return {"label": label, "unit": unit, "kind": kind, "options": options}

    @staticmethod
    def _option(feat: dict[str, Any], value: str) -> str:
        phrase = (feat.get("values") or {}).get(value)
        if phrase:
            return phrase[0].upper() + phrase[1:]
        return value.replace("_", " ")

    def value_text(self, f: dict[str, Any], raw: Any) -> str:
        """frontend src/lib/layout.ts valueText."""
        if f["kind"] == "boolean":
            return "Yes" if raw is True or raw == "true" else "No"
        text = str(raw)
        label = f["options"].get(text)
        if not label:
            return text
        if f["kind"] == "coded":
            return label
        noun = f" {f['label'].lower()}"
        return label[: -len(noun)] if label.lower().endswith(noun) else label

    def diagnosis_text(self, raw: str) -> str:
        """frontend src/lib/layout.ts diagnosisText."""
        v = raw.strip().upper()
        if self.icd9_re.fullmatch(v) or self.icd9_re.match(v):
            e = self.icd9.get(v) or self.icd9.get(_uci_form(v))
            return (
                f"{v} – {e['name']} ({e['group']})"
                if e
                else f"{v} – ICD-9 code not in the training data's list"
            )
        if self.icd10_re.match(v):
            return f"{v} – ICD-10: {self.icd10_note}"
        return v  # fmt: skip


def _uci_form(code: str) -> str:
    if code[:1] in ("V", "E"):
        return code
    whole, _, part = code.partition(".")
    n = str(int(whole))
    return f"{n}.{part}" if part else n


def _cell(v: Any) -> str:
    return "" if v is None else str(v).replace("|", "\\|")


def _pct(x: float | None) -> str:
    """As the report prints it (JavaScript toFixed(1) of the unrounded probability)."""
    return "—" if x is None else f"{x * 100:.1f}%"


def _factors(expl: dict[str, Any] | None, names: dict[str, str]) -> str:
    if not expl:
        return "—"
    parts = []
    for key, arrow in (("top_increasing", "↑"), ("top_decreasing", "↓")):
        items = expl.get(key) or []
        if items:
            parts.append(
                f"{arrow} " + ", ".join(f"{names.get(k, k)} {share:.1f}%" for k, _, share in items)
            )
    return "<br>".join(parts) or "—"


STATUS_TEXT = {
    "ok": "OK",
    "not_applicable": "Not applicable",
    "insufficient_data": "Insufficient data",
    "invalid": "Invalid input",
}


def _output_rows(
    case: dict[str, Any], full: dict[str, Any], names: dict[str, str]
) -> list[list[str]]:
    """Statuses, categories, flags and factors from the expected outputs; probabilities from the
    full response."""
    e = case["expected"]
    a, b, c = e["early_detection"], e["complications"], e["readmission"]
    fa, fb, fc = (full["modules"][k] for k in ("early_detection", "complications", "readmission"))
    rows: list[list[str]] = []

    def add(model: str, status: str, prob: Any, cat: Any, flags: str, expl: Any) -> None:
        ok = status == "ok"
        rows.append(
            [
                model,
                STATUS_TEXT.get(status, status),
                _pct(prob) if ok else "—",
                cat if ok and cat else "—",
                flags if ok else "—",
                _factors(expl, names) if ok else "—",
            ]
        )

    lab = "Lab-test prompt: " + ("yes" if a.get("recommend_lab_test") else "no")
    add("A · Elevated risk (HbA1c ≥ 5.7%)", a["status"], fa.get("probability"),
        a.get("risk_category"), "—", a.get("explanation"))  # fmt: skip
    add("A · Lab-test prompt (HbA1c ≥ 6.5%)", a["status"],
        fa.get("undiagnosed_diabetes_probability"),
        ("Prompt shown" if a.get("recommend_lab_test") else "No prompt"), lab,
        a.get("lab_test_explanation"))  # fmt: skip
    for n in COMPLICATIONS:
        comp = (b.get("complications") or {}).get(n) if b["status"] == "ok" else None
        status = comp["status"] if comp else b["status"]
        fcomp = (fb.get("complications") or {}).get(n) or {}
        add(f"B · {COMPLICATION_TITLE[n]}", status, fcomp.get("probability"),
            (comp or {}).get("risk_category"), "—", (comp or {}).get("explanation"))  # fmt: skip
    top = "Top 20%: " + ("yes" if c.get("in_top_20_percent") else "no")
    add("C · 30-day readmission", c["status"], fc.get("probability"), c.get("risk_category"),
        top, c.get("explanation"))  # fmt: skip
    return rows


def required_for_case(root: Path, case: dict[str, Any], research: bool) -> set[str]:
    """The inputs the form requires for this patient (configs/required_fields.yaml): routing
    questions plus every input of each module that runs (its recorded status), skip rules
    applied; Research view adds the research models' inputs for Module B."""
    data = rf.load(root)
    values = case["input"]
    status = {
        "A": case["expected"]["early_detection"]["status"],
        "B": case["expected"]["complications"]["status"],
        "C": case["expected"]["readmission"]["status"],
    }

    def skipped(rule: dict[str, Any] | None) -> bool:
        return bool(rule) and values.get(rule["field"]) is rule["equals"]  # type: ignore[index]

    out = {r["field"] for r in data["routing"] if not skipped(r.get("skip_if"))}
    for m, st in status.items():
        if st == "not_applicable":
            continue
        reqs = list(data["modules"][m]["requirements"])
        if research and m in data["research"]:
            reqs += data["research"][m]["requirements"]
        out |= {f for r in reqs if not skipped(r.get("skip_if")) for f in r["form"]}
    return out


def render(root: Path) -> str:
    layout = form_layout.load(root)
    data = json.loads((root / CASES).read_text(encoding="utf-8"))
    cases = data["cases"]
    full = json.loads((root / RESULTS).read_text(encoding="utf-8"))["cases"]
    fields = Fields(root)
    display = json.loads((root / GENERATED / "feature_display.json").read_text(encoding="utf-8"))
    names = {k: v["name"] for k, v in display["features"].items()}
    names.update({k: v["name"] for k, v in display["groups"].items()})
    # "1 Patient & demographics", or "7a Admission" for a titled sub-section (as the report)
    section: dict[tuple[str, str], str] = {}
    for n, st in enumerate(layout.steps, start=1):
        titled = [g for g in st["groups"] if g.get("title")]
        for g in st["groups"]:
            label = f"{n} {st['title']}"
            if g.get("title"):
                label = f"{n}{chr(97 + titled.index(g))} {g['title']}"
            section[(st["key"], g.get("key", ""))] = label
    item_of = {it.id: it for it in layout.items if it.kind not in ("auto", "medications")}
    meds = next(it for it in layout.items if it.kind == "medications")
    order = form_layout.input_order(layout)
    keys = [c["key"] for c in cases]

    lines = [
        "# Manual test sheet: example patients P1–P5",
        "",
        "<!-- Generated by scripts/build_manual_test_sheet.py from configs/form_layout.yaml and",
        "demo_data/super_cases.json; do not edit by hand. -->",
        "",
        "Research prototype, not a clinical diagnosis tool. The example patients are fictional.",
        "",
        "For each patient: on **Assessment** click **Load an example → " + " / ".join(keys) + "**,",
        "step through the form and check that every input below appears at its step, in this",
        'order, with this value and unit (drugs not listed stay "No"; inputs not listed stay',
        "empty). Then **Get report**: the report's *Information provided* page lists the same",
        "rows in the same order, and its *At a glance* table and module sections should show the",
        "expected outputs. Write what you see in **Actual** and mark **Pass?** (✓ / ✗).",
        "",
        "The outputs were recorded with the real models by scripts/build_super_cases.py;",
        "tests/backend/test_form_order.py checks they still match. Probabilities are the",
        "calibrated estimates as the report prints them (1 decimal place). Top factors are the",
        "explanation's three largest shares raising (↑) and lowering (↓) the estimate. A different",
        "value means a model, threshold or form change: stop and report it.",
        "",
        "`*` = required for this patient: an input a model of a module that runs uses",
        "(configs/required_fields.yaml), or a question that decides which modules run. The",
        "*Research view inputs* table lists inputs the form shows and sends only with Research",
        "view on (Module B's research models); leave them for a second pass with it on.",
        "",
    ]
    for case in cases:
        lines += [f"## {case['key']} – {case['label']}", "", case["description"], ""]
        research_ids = [f for f in case["input"] if getattr(item_of.get(f), "research", False)]
        default_ids = [f for f in case["input"] if f not in research_ids]
        tables = [
            (f"### {case['key']} inputs ({len(default_ids)}, in form order)", default_ids, False),
        ]
        if research_ids:
            tables.append(
                (
                    f"### {case['key']} Research view inputs ({len(research_ids)})",
                    research_ids,
                    True,
                )
            )
        for heading, ids, research in tables:
            required = required_for_case(root, case, research)
            lines += [
                heading,
                "",
                "| # | Section | Field | Id | * | Value | Unit | Actual | Pass? |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
            n = 0
            for fid in order:
                if fid not in ids:
                    continue
                n += 1
                raw = case["input"][fid]
                it = item_of.get(fid, meds)
                unit: str | None = None
                if fid == form_layout.PATIENT_ID:
                    label, value = "Patient ID", str(raw).strip()
                elif fid.startswith(form_layout.MED_PREFIX):
                    drug = fid.removeprefix(form_layout.MED_PREFIX)
                    label, value = drug[0].upper() + drug[1:], str(raw)
                elif it.kind == "diagnosis":
                    label, value = fields.field(fid)["label"], fields.diagnosis_text(str(raw))
                else:
                    f = fields.field(fid)
                    label, value, unit = f["label"], fields.value_text(f, raw), f["unit"]
                lines.append(
                    f"| {n} | {section[(it.step, it.group)]} | {_cell(label)} | `{fid}` | "
                    f"{'*' if fid in required else ''} | {_cell(value)} | {_cell(unit)} |  |  |"
                )
            lines.append("")
        lines += [
            f"### {case['key']} expected outputs",
            "",
            "| Model | Status | Probability | Category | Flags | Top 3 factors | Actual | Pass? |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for row in _output_rows(case, full[case["key"]], names):
            lines.append("| " + " | ".join(_cell(x) for x in row) + " |  |  |")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = get_project_root()
    text = render(root)
    path = root / OUT
    if "--check" in args:
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current.replace("\r\n", "\n") != text:
            print(
                f"{OUT.as_posix()} is out of date (run python scripts/build_manual_test_sheet.py)"
            )
            return 1
        print(f"{OUT.as_posix()} is up to date")
        return 0
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
