"""Audit of the individual-assessment form: every combined-request field against the models.

For each field of the combined request (backend/app/schemas/combined.py) this works out, from
the model metadata (features and core fields) and the predictors' field maps:

- which models read it, directly or through a derived feature (e.g. ``height_cm`` ->
  ``waist_height_ratio``);
- its role per module: ``core`` (missing -> ``insufficient_data``), ``recommended`` (a feature
  of a served model), ``optional`` (only research / exploratory models), ``eligibility`` (only
  decides whether the module applies) or unused;
- its place on the form (configs/form_layout.yaml, read by backend/app/services/form_layout.py):
  ``asked`` (step, sub-section, position, * required, shown-if condition), ``research`` (asked
  only with Research view on), ``derived`` (computed), ``removed`` (with the reason) or
  ``unused``.

``derived_examples`` computes the form's read-only values for a few fictional inputs with the
real predictor code, so the frontend's display formulas are tested against it.

Nothing here predicts anything. Used by scripts/audit_form_fields.py (writes
documentation/form_fields.md) and scripts/export_frontend_meta.py (form_meta.json).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from backend.app.schemas.combined import ENCOUNTER_FIELDS, SECTIONS
from backend.app.services import form_layout
from backend.app.services.combined import (
    RACE_TO_UCI,
    SEX_TO_UCI,
    module_a_record,
    module_c_record,
)
from backend.app.services.templates import A_CORE, _c_core
from modules.complication_intelligence.prediction import schema as b_schema
from modules.early_detection.prediction import schema as a_schema
from modules.hospital_outcome.prediction import schema as c_schema
from modules.hospital_outcome.training.features import AGE_BANDS

ENC = "hospital_encounter"
#: models shown in the default report; research / exploratory ones only in the Research view
SERVED = {
    "A": {
        "elevated_risk": "module_a/elevated_risk",
        "undiagnosed_diabetes": "module_a/undiagnosed_diabetes",
    },
    "B": {
        "kidney": "module_b/kidney_reduced",
        "cardiovascular": "module_b/cardiovascular",
        "eye": "module_b/eye",
        "neuropathy": "module_b/neuropathy",
    },
    "C": {"readmission": "module_c/readmit_30d"},
}
RESEARCH = {
    "B": {
        "kidney_full (research)": "module_b/kidney",
        "cv_survival (exploratory)": "module_b/cardiovascular_survival",
    }
}

# Derived model features -> the friendly fields they are computed from (Phase 03 code:
# shared/data_processing/nhanes.derive_features and the predictors' _to_row).
NHANES_DERIVED: dict[str, list[str]] = {
    "BMXBMI": ["height_cm", "weight_kg"],  # when BMI itself is not given
    "bmi_category": ["bmi", "height_cm", "weight_kg"],
    "age_group": ["age_years"],
    "waist_height_ratio": ["waist_cm", "height_cm"],
    "non_hdl": ["total_cholesterol", "hdl_cholesterol"],
    "hypertension": ["systolic_bp", "diastolic_bp", "told_high_bp", "on_bp_medication"],
    "diabetes_duration": ["age_years", "age_at_diagnosis", "diabetes_duration_years"],
    "diabetes_treatment": ["taking_insulin", "taking_diabetes_pills"],
    "RIDRETH1": ["race_ethnicity"],
    "drinks_per_day": ["drank_alcohol_past_year"],  # skip rule: 0 for non-drinkers
    "on_bp_meds": ["told_high_bp"],  # skip rule: never told -> not on medication
    # Cox model predictors (models/module_b/cardiovascular_survival/metadata.json)
    "male": ["sex"],
    "current_smoker": ["smoking_status"],
    "insulin_treated": ["taking_insulin"],
}
C_DERIVED: dict[str, list[str]] = {
    "age_ordinal": ["age_band", "age_years", "demographics.age_years"],
    "gender": ["demographics.sex"],
    "race": ["demographics.race_ethnicity"],
    "change": ["medication_changed"],
    "diabetesMed": ["on_diabetes_medication"],
    "total_prior_visits": ["number_outpatient", "number_emergency", "number_inpatient"],
    **{f"diag_{k}_group": [f"diag_{k}", f"diag_{k}_icd10", f"diag_{k}_group"] for k in (1, 2, 3)},
}
ELIGIBILITY = {
    "A": ["age_years", "pregnant", "diagnosed_diabetes", "taking_diabetes_medication",
          "taking_insulin", "taking_diabetes_pills"],  # fmt: skip
    "B": ["age_years", "diagnosed_diabetes"],
    "C": ["discharge_disposition"],  # death / hospice -> not_applicable
}
ROLE_ORDER = ["core", "recommended", "optional", "eligibility"]


def load_layout(root: Path) -> dict[str, Any]:
    form_layout.load(root)  # validates the steps (every field asked once, derived or removed)
    layout: dict[str, Any] = yaml.safe_load(
        (root / "configs" / "form_layout.yaml").read_text(encoding="utf-8")
    )
    meds = yaml.safe_load((root / "configs" / "module_c.yaml").read_text(encoding="utf-8"))
    layout["medications"] = list(meds["medications"])
    return layout


def _features(root: Path, model_dir: str) -> list[str]:
    meta = json.loads((root / "models" / model_dir / "metadata.json").read_text(encoding="utf-8"))
    if "features" in meta:
        return list(meta["features"]["numeric"]) + list(meta["features"]["categorical"])
    return list(meta["predictors"])


def _core_fields(root: Path, model_dir: str) -> list[str]:
    meta = json.loads((root / "models" / model_dir / "metadata.json").read_text(encoding="utf-8"))
    return list(meta.get("core_fields") or [])


def _sources(module: str, feature: str) -> list[str]:
    """Field ids (``section.name``) that feed one model feature."""
    if module == "C":
        direct = {v: k for k, v in c_schema.FIELD_MAP.items()}
        names = [direct[feature]] if feature in direct else []
        if feature in c_schema.ID_FIELDS + c_schema.FREE_CATEGORY_FIELDS:
            names = [feature]
        names += C_DERIVED.get(feature, [])
        return [n if "." in n else f"{ENC}.{n}" for n in dict.fromkeys(names)]
    fmap = a_schema.FIELD_MAP if module == "A" else b_schema.FIELD_MAP
    names = [k for k, v in fmap.items() if v == feature] + NHANES_DERIVED.get(feature, [])
    return [field_id(n) for n in dict.fromkeys(names) if field_id(n, strict=False)]


def field_id(name: str, strict: bool = True) -> str:
    for section, names in SECTIONS.items():
        if name in names:
            return f"{section}.{name}"
    if strict:
        raise KeyError(name)
    return ""


def _core(root: Path) -> dict[str, dict[str, str]]:
    """field id -> {module: core text}."""
    out: dict[str, dict[str, str]] = {}
    for name, text in A_CORE.items():
        out.setdefault(field_id(name), {})["A"] = text
    b: dict[str, list[str]] = {}
    for comp, d in SERVED["B"].items():
        for f in _core_fields(root, d):
            for x in (
                ["age_at_diagnosis", "diabetes_duration_years"] if f == "diabetes_duration" else [f]
            ):
                b.setdefault(field_id(x), []).append(comp)
    for fid, comps in b.items():
        out.setdefault(fid, {})["B"] = "core for " + ", ".join(comps)
    for name, text in _c_core().items():
        out.setdefault(f"{ENC}.{name}", {})["C"] = text
    return out


def all_fields() -> list[str]:
    return [f"{s}.{n}" for s, names in SECTIONS.items() for n in names] + [
        f"{ENC}.{n}" for n in ENCOUNTER_FIELDS
    ]


def audit(root: Path) -> list[dict[str, Any]]:
    """One row per combined-request field: asked ones in form order, then derived, removed."""
    layout = load_layout(root)
    lay = form_layout.load(root)
    step_title = {s["key"]: s["title"] for s in lay.steps}
    group_title = {
        (s["key"], g.get("key", "")): g.get("title") for s in lay.steps for g in s["groups"]
    }
    placed: dict[str, tuple[int, form_layout.Item]] = {}
    for pos, it in enumerate(lay.items):
        for f in it.fields:
            placed[f] = (pos, it)
    core = _core(root)
    used: dict[str, dict[str, list[str]]] = {}  # field -> module -> [model labels]
    research: dict[str, dict[str, list[str]]] = {}
    for module, models in SERVED.items():
        for label, d in models.items():
            for feat in _features(root, d):
                for fid in _sources(module, feat):
                    used.setdefault(fid, {}).setdefault(module, [])
                    if label not in used[fid][module]:
                        used[fid][module].append(label)
    for module, models in RESEARCH.items():
        for label, d in models.items():
            for feat in _features(root, d):
                for fid in _sources(module, feat):
                    research.setdefault(fid, {}).setdefault(module, [])
                    if label not in research[fid][module]:
                        research[fid][module].append(label)
    rows = []
    for fid in all_fields():
        section, name = fid.split(".", 1)
        roles: dict[str, str] = {}
        for m in ("A", "B", "C"):
            if fid in core and m in core[fid]:
                roles[m] = core[fid][m]
            elif m in used.get(fid, {}):
                roles[m] = "recommended"
            elif m in research.get(fid, {}):
                roles[m] = "optional"
            elif (m == "C") == (section == ENC) and name in ELIGIBILITY[m]:
                roles[m] = "eligibility"
        # demographics feed Module C through the combined mapping
        if section == "demographics" and "C" in used.get(fid, {}):
            roles.setdefault("C", "core" if name == "age_years" else "recommended")
            if name == "age_years":
                roles["C"] = "core: age_band or age_years (from demographics)"
        place: dict[str, Any] | None = None
        if fid in layout["derived"]:
            form = "derived"
        elif fid in lay.removed:
            form = "removed"
        elif not roles:
            form = "unused"
        else:
            pos, it = placed[fid]
            form = "research" if it.research else "asked"
            place = {
                "position": pos,
                "step": step_title[it.step],
                "group": group_title[(it.step, it.group)],
                "required": it.required,
                "show_if": it.show_if,
                "toggle": it.toggle,
                "diagnosis_slot": it.slot,
            }
        labels = {m: used.get(fid, {}).get(m, []) + research.get(fid, {}).get(m, []) for m in "ABC"}
        rows.append(
            {
                "id": fid,
                "section": section,
                "name": name,
                "roles": roles,
                "models": {m: v for m, v in labels.items() if v},
                "form": form,
                "place": place,
                "derived_from": layout["derived"].get(fid),
                "removed_because": lay.removed.get(fid),
            }
        )
    rank = {"asked": 0, "research": 0, "derived": 1, "removed": 2, "unused": 3}
    return sorted(
        rows, key=lambda r: (rank[r["form"]], r["place"]["position"] if r["place"] else 0)
    )


# ------------------------------------------------------------------ derived display values
#: fictional inputs (combined request sections, flattened) for the frontend formula tests
DERIVED_CASES: list[dict[str, Any]] = [
    {"age_years": 52, "sex": "female", "race_ethnicity": "nh_black", "height_cm": 162,
     "weight_kg": 82.4, "waist_cm": 104, "systolic_bp": 134, "diastolic_bp": 82,
     "total_cholesterol": 205, "hdl_cholesterol": 48, "told_high_bp": False},
    {"age_years": 39, "sex": "male", "race_ethnicity": "other_multi", "height_cm": 180,
     "weight_kg": 70, "systolic_bp": 118, "diastolic_bp": 70, "told_high_bp": False,
     "diagnosed_diabetes": True, "age_at_diagnosis": 31, "taking_insulin": False,
     "taking_diabetes_pills": False},
    {"age_years": 60, "sex": "female", "race_ethnicity": "mexican_american", "height_cm": 155.5,
     "weight_kg": 61.3, "waist_cm": 88, "systolic_bp": 128, "diastolic_bp": 79,
     "on_bp_medication": True, "diagnosed_diabetes": True, "age_at_diagnosis": 60,
     "taking_insulin": True},
    {"age_years": 75, "sex": "male", "systolic_bp": 129, "told_high_bp": False,
     "total_cholesterol": 150},
]  # fmt: skip
ENCOUNTER_CASES: list[dict[str, Any]] = [
    {"number_outpatient": 1, "number_emergency": 0, "number_inpatient": 2,
     "medications": {"insulin": "Up", "metformin": "Steady", "glipizide": "Down"}},
    {"number_outpatient": 0, "number_emergency": 3, "medications": {}},
    {"number_inpatient": 0, "number_outpatient": 0, "number_emergency": 0,
     "medications": {"pioglitazone": "Steady"}},
]  # fmt: skip


def _num(v: Any) -> Any:
    if v is None or pd.isna(v):
        return None
    return float(v) if not isinstance(v, str) else v


def derived_examples(root: Path) -> dict[str, Any]:
    """Expected read-only values, computed by the predictors' own code paths."""
    from modules.complication_intelligence.prediction.predictor import _to_row as b_row
    from modules.early_detection.prediction.predictor import _to_row as a_row
    from modules.early_detection.prediction.predictor import harmonised_features
    from modules.hospital_outcome.preprocessing.build import medication_counts
    from shared.data_processing.nhanes import derive_features, load_harmonisation

    harm = load_harmonisation()
    layout = load_layout(root)
    patients = []
    for case in DERIVED_CASES:
        rec = a_schema.ModuleAInput(
            **{
                k: v
                for k, v in case.items()
                if k in a_schema.FIELD_MAP or k in a_schema.ModuleAInput.model_fields
            }
        )
        row, _ = a_row(rec)
        row["DIQ010"] = 1.0 if case.get("diagnosed_diabetes") else 2.0
        row["DID040"] = case.get("age_at_diagnosis")
        df = harmonised_features(pd.DataFrame([row]), harm).iloc[0]
        duration = None
        if case.get("diagnosed_diabetes"):
            b_fields = b_schema.ModuleBInput.model_fields
            brec = b_schema.ModuleBInput(**{k: v for k, v in case.items() if k in b_fields})
            bdf = derive_features(pd.DataFrame([b_row(brec)]), harm)
            duration = _num(bdf["diabetes_duration"].iloc[0])
        taking = module_a_record(case)["taking_diabetes_medication"]
        c = module_c_record({**case, "encounter": {}})
        assert c is not None
        crec = c_schema.ModuleCInput(**c)
        patients.append(
            {
                "input": case,
                "expected": {
                    "bmi": _num(df["BMXBMI"]),
                    "waist_height_ratio": _num(df["waist_height_ratio"]),
                    "non_hdl": _num(df["non_hdl"]),
                    "age_group": _num(df["age_group"]),
                    "hypertension": _num(df["hypertension"]),
                    "diabetes_duration_years": duration,
                    "taking_diabetes_medication": taking,
                    "encounter_age_band": AGE_BANDS[crec.age_ordinal()],  # type: ignore[index]
                    "encounter_gender": c.get("gender"),
                    "encounter_race": c.get("race"),
                },
            }
        )
    encounters = []
    for case in ENCOUNTER_CASES:
        drugs = {
            d: case["medications"].get(d, layout["medication_default"])
            for d in layout["medications"]
        }
        counts = medication_counts(pd.DataFrame([drugs]), layout["medications"]).iloc[0]
        visits: list[int | None] = [
            case.get(k) for k in ("number_outpatient", "number_emergency", "number_inpatient")
        ]
        provided = [v for v in visits if v is not None]
        encounters.append(
            {
                "input": case,
                "expected": {
                    **{k: int(v) for k, v in counts.items()},
                    "insulin": drugs["insulin"],
                    "metformin": drugs["metformin"],
                    "on_diabetes_medication": bool(counts["n_meds_used"] > 0),
                    "total_prior_visits": sum(provided) if len(provided) == len(visits) else None,
                },
            }
        )
    return {"patients": patients, "encounters": encounters}


def form_meta(root: Path) -> dict[str, Any]:
    """The frontend's copy: layout, medication list, mappings, derivation parameters, tests."""
    layout = load_layout(root)
    harm = yaml.safe_load(
        (root / "configs" / "nhanes_harmonisation.yaml").read_text(encoding="utf-8")
    )
    d = harm["derived"]
    rows = audit(root)
    return {
        "routing": layout["routing"],
        "eligibility": layout["eligibility"],
        "derived": layout["derived"],
        "medications": layout["medications"],
        "medication_statuses": layout["medication_statuses"],
        "medication_default": layout["medication_default"],
        "sex_to_uci": SEX_TO_UCI,
        "race_to_uci": RACE_TO_UCI,
        "age_bands": AGE_BANDS,
        "age_group": {
            "bins": [float(b) for b in d["age_group"]["bins"][:-1]],
            "labels": d["age_group"]["labels"],
        },
        "hypertension": {
            "sbp_min": d["hypertension"]["sbp_min"],
            "dbp_min": d["hypertension"]["dbp_min"],
        },
        "form": {r["id"]: r["form"] for r in rows},
        # per-module role of each field (core..., recommended, optional = research models
        # only, eligibility): the report's data completeness and "Not provided" lists
        "roles": {r["id"]: r["roles"] for r in rows if r["roles"]},
        "examples": derived_examples(root),
    }


__all__ = ["audit", "derived_examples", "form_meta", "load_layout"]
