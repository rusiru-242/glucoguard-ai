"""Batch upload templates: header + one example row (CSV / XLSX) and a data dictionary (XLSX).

Columns are the predictors' input fields; types, units, ranges and allowed values are read
from the Pydantic schemas and the model metadata, so the dictionary cannot drift from what the
API accepts. Combined files use the section fields plus the encounter fields prefixed
``encounter_``.

Columns the models need (configs/required_fields.yaml) carry a trailing ``*`` in the template
header (``age_years*``) and a "required_for" entry in the dictionary. Uploads stay lenient: the
mark is dropped when a file is read (shared/utilities/io.read_table), empty cells are allowed
and those estimates are less certain.
"""

from __future__ import annotations

import io
from typing import Any

import pandas as pd
from pydantic import BaseModel

from backend.app.schemas import examples as ex
from backend.app.schemas.combined import ENCOUNTER_FIELDS, SECTIONS
from backend.app.services import required_fields as rf
from backend.app.services.disclaimer import DISCLAIMER
from backend.app.services.registry import ModelRegistry
from modules.complication_intelligence.prediction.schema import ModuleBInput
from modules.early_detection.prediction.schema import ModuleAInput
from modules.hospital_outcome.prediction.schema import CORE_FIELDS as C_CORE
from modules.hospital_outcome.prediction.schema import ModuleCInput
from shared.utilities.io import REQUIRED_MARK
from shared.utilities.paths import get_project_root

MODULES = ("early-detection", "complications", "readmission", "combined")
CODE = {"early-detection": "A", "complications": "B", "readmission": "C", "combined": "combined"}
ENCOUNTER_PREFIX = "encounter_"
#: Module A core fields (see modules/early_detection/prediction/predictor.eligibility):
#: age, sex, systolic BP, and BMI (or height + weight) or waist.
A_CORE = {
    "age_years": "core",
    "sex": "core",
    "systolic_bp": "core",
    "bmi": "core: bmi, or height_cm + weight_kg, or waist_cm",
    "height_cm": "core: bmi, or height_cm + weight_kg, or waist_cm",
    "weight_kg": "core: bmi, or height_cm + weight_kg, or waist_cm",
    "waist_cm": "core: bmi, or height_cm + weight_kg, or waist_cm",
}
SCHEMAS: dict[str, type[BaseModel]] = {"A": ModuleAInput, "B": ModuleBInput, "C": ModuleCInput}


def combined_columns() -> list[str]:
    cols = ["patient_id"] + [f for fields in SECTIONS.values() for f in fields]
    return cols + [ENCOUNTER_PREFIX + f for f in ENCOUNTER_FIELDS]


def columns(module: str) -> list[str]:
    code = CODE[module]
    if code == "combined":
        return combined_columns()
    return list(SCHEMAS[code].model_fields)


def flatten_combined(record: dict[str, Any]) -> dict[str, Any]:
    """Nested combined request -> one flat template row."""
    row: dict[str, Any] = {"patient_id": record.get("patient_id")}
    for section in SECTIONS:
        row |= record.get(section) or {}
    for k, v in (record.get("hospital_encounter") or {}).items():
        row[ENCOUNTER_PREFIX + k] = v
    return row


def example_row(module: str) -> dict[str, Any]:
    code = CODE[module]
    source = {
        "A": ex.EARLY_DETECTION,
        "B": ex.COMPLICATIONS,
        "C": ex.READMISSION,
        "combined": flatten_combined(ex.COMBINED),
    }[code]
    return {c: source.get(c) for c in columns(module)}


def _column(code: str, field: str) -> str:
    """Requirement field (module field, or combined id ``section.name``) -> template column."""
    if code != "combined":
        return field
    section, name = field.split(".", 1)
    return ENCOUNTER_PREFIX + name if section == "hospital_encounter" else name


def required_columns(module: str) -> dict[str, list[str]]:
    """Template column -> the modules (A, B, C) whose served models need it. An alternative
    (BMI or height + weight) is marked only when no alternative is already required on its
    own; then its first alternative is marked."""
    code = CODE[module]
    data = rf.load(get_project_root())
    key = "combined" if code == "combined" else "api"
    out: dict[str, list[str]] = {}
    modules = ("A", "B", "C") if code == "combined" else (code,)
    singles = {
        r[key][0][0]
        for m in modules
        for r in data["modules"][m]["requirements"]
        if len(r[key]) == 1 and len(r[key][0]) == 1
    }
    for m in modules:
        for r in data["modules"][m]["requirements"]:
            alts = r[key]
            covered = [a for a in alts if set(a) <= singles] if len(alts) > 1 else []
            for f in covered[0] if covered else alts[0]:
                col = _column(code, f)
                if m not in out.setdefault(col, []):
                    out[col].append(m)
    return out


def template_frame(module: str) -> pd.DataFrame:
    """Header (required columns marked ``*``) + one example row."""
    marked = required_columns(module)
    row = example_row(module)
    cols = [c + REQUIRED_MARK if c in marked else c for c in columns(module)]
    return pd.DataFrame([list(row.values())], columns=cols)


def _prop_info(prop: dict[str, Any]) -> dict[str, Any]:
    types, allowed, lo, hi = [], [], None, None
    for alt in prop.get("anyOf", [prop]):
        t = alt.get("type")
        if t and t != "null":
            types.append(
                {
                    "number": "number",
                    "integer": "integer",
                    "string": "text",
                    "boolean": "true/false",
                }.get(t, t)
            )
        allowed += alt.get("enum", [])
        lo = alt.get("minimum", lo)
        hi = alt.get("maximum", hi)
    return {"type": " or ".join(dict.fromkeys(types)), "allowed": allowed, "min": lo, "max": hi}


def _b_core(reg: ModelRegistry) -> dict[str, str]:
    out: dict[str, list[str]] = {}
    for name, m in reg.b.models.items():
        for f in m.core_fields:
            fields = (
                ["age_at_diagnosis", "diabetes_duration_years"] if f == "diabetes_duration" else [f]
            )
            for x in fields:
                out.setdefault(x, []).append(name)
    return {f: "core for " + ", ".join(v) for f, v in out.items()}


def _c_core() -> dict[str, str]:
    out = {f: "core" for f in C_CORE if f not in {"age", "diag_1"}}
    out |= {f: "core: age_band or age_years" for f in ("age_band", "age_years")}
    out |= {
        f: "core: one of diag_1, diag_1_icd10, diag_1_group"
        for f in ("diag_1", "diag_1_icd10", "diag_1_group")
    }
    return out


def _c_allowed(reg: ModelRegistry, field: str) -> list[Any]:
    ref = reg.c.m.reference
    if field in ref["id_mappings"]:
        return [f"{k} = {v}" for k, v in ref["id_mappings"][field].items()]
    return (
        list(ref["categories"].get(field, []))
        if field in ("payer_code", "medical_specialty")
        else []
    )


def dictionary(module: str, reg: ModelRegistry) -> pd.DataFrame:
    code = CODE[module]
    parts: list[tuple[str, str, type[BaseModel], str]] = []  # (column, field, schema, section)
    if code == "combined":
        section_of = {f: s for s, fields in SECTIONS.items() for f in fields}
        for f in combined_columns()[1:]:
            if f.startswith(ENCOUNTER_PREFIX):
                parts.append((f, f[len(ENCOUNTER_PREFIX) :], ModuleCInput, "hospital_encounter"))
            else:
                src: type[BaseModel] = (
                    ModuleAInput if f in ModuleAInput.model_fields else ModuleBInput
                )
                parts.append((f, f, src, section_of[f]))
    else:
        parts = [(f, f, SCHEMAS[code], "") for f in columns(module) if f != "patient_id"]
    core = {"A": A_CORE, "B": _b_core(reg), "C": _c_core()}
    marked = required_columns(module)
    rows: list[dict[str, Any]] = [
        {
            "column": "patient_id",
            "section": "",
            "type": "text",
            "unit": "",
            "allowed_values": "",
            "min": None,
            "max": None,
            "used_for": "",
            "required_for": "",
            "description": "Your pseudonymous identifier (stored; no names)",
        }
    ]
    for col, field, schema, section in parts:
        props = schema.model_json_schema()["properties"][field]
        info = _prop_info(props)
        schema_code = next(c for c, s in SCHEMAS.items() if s is schema)
        modules = (
            [c for c, s in SCHEMAS.items() if field in s.model_fields]
            if code == "combined" and schema_code != "C"
            else [schema_code]
        )
        allowed = info["allowed"] or (_c_allowed(reg, field) if schema_code == "C" else [])
        used = "; ".join(f"{m}: {core[m].get(field, 'optional')}" for m in modules)
        rows.append(
            {
                "column": col,
                "section": section,
                "type": info["type"],
                "unit": props.get("unit", ""),
                "allowed_values": ", ".join(map(str, allowed)),
                "min": info["min"],
                "max": info["max"],
                "used_for": used,
                "required_for": ", ".join(marked.get(col, [])),
                "description": props.get("description", ""),
            }
        )
    return pd.DataFrame(rows)


def csv_bytes(module: str) -> bytes:
    return template_frame(module).to_csv(index=False).encode("utf-8")


def xlsx_bytes(module: str, reg: ModelRegistry) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        template_frame(module).to_excel(xw, sheet_name="data", index=False)
        dictionary(module, reg).to_excel(xw, sheet_name="data_dictionary", index=False)
        pd.DataFrame(
            {
                "note": [
                    DISCLAIMER,
                    "Fill one row per person (encounter for Module C). "
                    "Columns marked * are used by the models of the modules that run "
                    "(data_dictionary: required_for); an empty one is allowed, but that "
                    "estimate is less certain. Leave unknown values empty. Upload the 'data' "
                    "sheet only; other sheets are ignored.",
                ]
            }
        ).to_excel(xw, sheet_name="about", index=False)
    return buf.getvalue()


__all__ = [
    "ENCOUNTER_PREFIX",
    "MODULES",
    "columns",
    "csv_bytes",
    "dictionary",
    "example_row",
    "flatten_combined",
    "required_columns",
    "xlsx_bytes",
]
