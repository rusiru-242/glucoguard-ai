"""The assessment form layout (configs/form_layout.yaml): steps, groups and items in order.

Everything that lists patient inputs uses :func:`input_order` (or the items behind it), so the
form, the Review step, the printed "Information provided" page, the example patients
(demo_data/super_cases.json), the manual test sheet and the field audit share one order. No
models are needed here; nothing here predicts anything.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from backend.app.schemas.combined import ENCOUNTER_FIELDS, SECTIONS

ENC = "hospital_encounter"
PATIENT_ID = "patient_id"
MED_PREFIX = f"{ENC}.med_"
ITEM_KINDS = ("patient_id", "field", "auto", "diagnosis", "medications")


@dataclass(frozen=True)
class Item:
    """One placed item of the form, in order."""

    step: str
    group: str
    kind: str  # one of ITEM_KINDS
    #: form value id: "section.name"; "patient_id"; diagnosis -> "hospital_encounter.diag_N";
    #: auto -> the derived key (e.g. "bmi"); medications -> ""
    id: str
    #: combined-request fields this item fills (diagnosis: diag_N and diag_N_icd10)
    fields: tuple[str, ...] = ()
    required: bool = False
    research: bool = False
    show_if: dict[str, Any] | None = None
    #: the step's switch (e.g. "encounter"): shown and sent only when it is on
    toggle: str | None = None
    slot: int | None = None

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["fields"] = list(self.fields)
        return d


@dataclass
class Layout:
    steps: list[dict[str, Any]]
    items: list[Item]
    routing: list[str]
    eligibility: list[str]
    derived: dict[str, str]
    removed: dict[str, str]
    medications: list[str]
    medication_statuses: list[str]
    medication_default: str
    raw: dict[str, Any] = field(repr=False, default_factory=dict)


def all_combined_fields() -> list[str]:
    return [f"{s}.{n}" for s, names in SECTIONS.items() for n in names] + [
        f"{ENC}.{n}" for n in ENCOUNTER_FIELDS
    ]


def _item(step: dict[str, Any], group: dict[str, Any], spec: Any) -> Item:
    toggle = (step.get("toggle") or {}).get("key")
    base: dict[str, Any] = {"step": step["key"], "group": group.get("key", ""), "toggle": toggle}
    if spec == PATIENT_ID:
        return Item(kind="patient_id", id=PATIENT_ID, **base)
    if isinstance(spec, str):
        return Item(kind="field", id=spec, fields=(spec,), **base)
    if not isinstance(spec, dict):
        raise ValueError(f"form_layout: unreadable item {spec!r}")
    common: dict[str, Any] = {
        "required": bool(spec.get("required", False)),
        "research": bool(spec.get("research", False)),
        "show_if": spec.get("show_if"),
    }
    if "field" in spec:
        return Item(kind="field", id=spec["field"], fields=(spec["field"],), **common, **base)
    if "auto" in spec:
        return Item(kind="auto", id=spec["auto"], **common, **base)
    if "diagnosis" in spec:
        n = int(spec["diagnosis"])
        fields = (f"{ENC}.diag_{n}", f"{ENC}.diag_{n}_icd10")
        return Item(kind="diagnosis", id=fields[0], fields=fields, slot=n, **common, **base)
    if spec.get("medications"):
        return Item(kind="medications", id="", **common, **base)
    raise ValueError(f"form_layout: unreadable item {spec!r}")


def load(root: Path) -> Layout:
    raw: dict[str, Any] = yaml.safe_load(
        (root / "configs" / "form_layout.yaml").read_text(encoding="utf-8")
    )
    meds = yaml.safe_load((root / "configs" / "module_c.yaml").read_text(encoding="utf-8"))
    items = [
        _item(step, group, spec)
        for step in raw["steps"]
        for group in step["groups"]
        for spec in group["items"]
    ]
    layout = Layout(
        steps=raw["steps"],
        items=items,
        routing=list(raw["routing"]),
        eligibility=list(raw["eligibility"]),
        derived=dict(raw["derived"]),
        removed=dict(raw.get("removed") or {}),
        medications=list(meds["medications"]),
        medication_statuses=list(raw["medication_statuses"]),
        medication_default=raw["medication_default"],
        raw=raw,
    )
    problems = check(layout)
    if problems:
        raise ValueError("configs/form_layout.yaml: " + "; ".join(problems))
    return layout


def check(layout: Layout) -> list[str]:
    """Every combined field asked once, derived or removed (never two of them); valid refs."""
    known = set(all_combined_fields())
    problems: list[str] = []
    asked: list[str] = [f for it in layout.items for f in it.fields]
    for fid in asked:
        if fid not in known:
            problems.append(f"unknown field {fid}")
    dupes = {f for f in asked if asked.count(f) > 1}
    if dupes:
        problems.append(f"asked more than once: {sorted(dupes)}")
    for name, group in (("derived", layout.derived), ("removed", layout.removed)):
        for fid in group:
            if fid not in known:
                problems.append(f"unknown {name} field {fid}")
            if fid in asked:
                problems.append(f"{fid} is both asked and {name}")
    both = set(layout.derived) & set(layout.removed)
    if both:
        problems.append(f"both derived and removed: {sorted(both)}")
    missing = known - set(asked) - set(layout.derived) - set(layout.removed)
    if missing:
        problems.append(f"not placed, derived or removed: {sorted(missing)}")
    for it in layout.items:
        if it.show_if and it.show_if.get("field") not in asked:
            problems.append(f"{it.id}: show_if refers to a field that is not asked")
    for fid in [*layout.routing, *layout.eligibility]:
        if fid not in asked:
            problems.append(f"routing / eligibility field {fid} is not asked")
    return problems


def input_order(layout: Layout) -> list[str]:
    """Form value ids of every input, in form order (the drug list expands to its drugs)."""
    out: list[str] = []
    for it in layout.items:
        if it.kind == "medications":
            out += [f"{MED_PREFIX}{d}" for d in layout.medications]
        elif it.kind != "auto":
            out.append(it.id)
    return out


def frontend_copy(layout: Layout) -> dict[str, Any]:
    """What the frontend reads (generated/form_layout.json)."""
    steps = []
    for step in layout.steps:
        groups = []
        for group in step["groups"]:
            items = [it.as_dict() for it in layout.items if it.step == step["key"]]
            items = [i for i in items if i["group"] == group.get("key", "")]
            groups.append(
                {"key": group.get("key", ""), "title": group.get("title"), "items": items}
            )
        steps.append(
            {
                "key": step["key"],
                "title": step["title"],
                "description": step["description"],
                "toggle": step.get("toggle"),
                "groups": groups,
            }
        )
    return {
        "source": "configs/form_layout.yaml",
        "steps": steps,
        "input_order": input_order(layout),
        "routing": layout.routing,
        "eligibility": layout.eligibility,
        "derived": layout.derived,
        "removed": layout.removed,
    }


__all__ = [
    "ENC",
    "MED_PREFIX",
    "PATIENT_ID",
    "Item",
    "Layout",
    "all_combined_fields",
    "check",
    "frontend_copy",
    "input_order",
    "load",
]
