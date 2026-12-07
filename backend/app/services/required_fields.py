"""Required inputs per module: every feature of the served models -> the inputs that feed it.

Built from the committed model metadata (``models/*/metadata.json``: features, or the Cox
model's predictors), the predictors' field maps (friendly field -> model column) and the
derivations the predictors apply (BMI from height and weight, waist-to-height ratio, non-HDL,
hypertension status, age band, years since diagnosis, diabetes treatment, the Module C
medication counts and prior-visit total). ``scripts/build_required_fields.py`` writes the
result to configs/required_fields.yaml; CI fails when that file is out of date.

A *requirement* is one slot that must be filled: a list of alternatives, each a set of
fields that must all be given (``bmi`` or ``height_cm + weight_kg``). Three spellings of the
same slot are stored:

- ``api``      -- the module endpoint's field names (POST /predict/early-detection, ...);
- ``combined`` -- combined-request field ids ``section.name`` (Module C age, sex and race
  default to the demographics, so those are extra alternatives);
- ``form``     -- the form inputs that fill it (``[]`` for the Module C medication summary,
  which the drug list always gives: each drug defaults to "No").

``skip_if`` repeats the predictors' skip rules: a field whose value is implied by another
answer (never told of high blood pressure -> not on medication; no alcohol in the past year ->
0 drinks per day) is not required then.

Used by the ``strict=true`` option of the predict endpoints, by the batch job summary (rows
missing required features) and, exported, by the form. Nothing here predicts anything; the
models, thresholds and predictors are unchanged.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

import yaml

from backend.app.services import form_layout
from modules.complication_intelligence.prediction import schema as b_schema
from modules.early_detection.prediction import schema as a_schema
from modules.hospital_outcome.prediction import schema as c_schema

CONFIG = Path("configs") / "required_fields.yaml"
ENC = form_layout.ENC

#: served models (the default report)
SERVED: dict[str, dict[str, str]] = {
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
#: research / exploratory models: requirements only with Research view (form) or the API flag
RESEARCH: dict[str, dict[str, str]] = {
    "B": {"kidney_full": "module_b/kidney", "cv_survival": "module_b/cardiovascular_survival"}
}
RESEARCH_FLAG = {"kidney_full": "include_research_models", "cv_survival": "include_exploratory"}
TITLES = {"A": "Early detection", "B": "Complication risk", "C": "30-day readmission"}
RUNS_WHEN = {
    "A": "not diagnosed, not taking insulin or diabetes pills, age 20 or over, not pregnant",
    "B": "diagnosed with diabetes, age 20 or over",
    "C": "the 'Patient is being discharged from hospital' switch is on (an encounter is "
    "given), and the discharge is not to death or hospice",
}

# Derived model features -> alternatives of friendly (module endpoint) fields, as the
# predictors compute them (shared/data_processing/nhanes.derive_features, the predictors'
# _to_row). A single alternative with several fields means all of them.
NHANES_DERIVED: dict[str, list[list[str]]] = {
    "BMXBMI": [["bmi"], ["height_cm", "weight_kg"]],
    "bmi_category": [["bmi"], ["height_cm", "weight_kg"]],
    "age_group": [["age_years"]],
    "waist_height_ratio": [["waist_cm", "height_cm"]],
    "non_hdl": [["total_cholesterol", "hdl_cholesterol"]],
    "hypertension": [["systolic_bp", "diastolic_bp", "told_high_bp", "on_bp_medication"]],
    "diabetes_duration": [["age_at_diagnosis"], ["diabetes_duration_years"]],
    "diabetes_treatment": [["taking_insulin", "taking_diabetes_pills"]],
    "RIDRETH1": [["race_ethnicity"]],
    # Cox model predictors (models/module_b/cardiovascular_survival/metadata.json)
    "male": [["sex"]],
    "current_smoker": [["smoking_status"]],
    "insulin_treated": [["taking_insulin"]],
}
C_DERIVED: dict[str, list[list[str]]] = {
    "age_ordinal": [["age_years"], ["age_band"]],
    "change": [["medication_changed"]],
    "diabetesMed": [["on_diabetes_medication"]],
    "total_prior_visits": [["number_outpatient", "number_emergency", "number_inpatient"]],
    **{
        f"diag_{k}_group": [[f"diag_{k}"], [f"diag_{k}_icd10"], [f"diag_{k}_group"]]
        for k in (1, 2, 3)
    },
}
#: skip rules (training-data conventions in the predictors): field -> (other field, value)
SKIP_IF: dict[str, tuple[str, bool]] = {
    "on_bp_medication": ("told_high_bp", False),
    "drinks_per_day": ("drank_alcohol_past_year", False),
}
#: Module C fields the combined request fills from the demographics when the encounter has none
C_FROM_DEMOGRAPHICS = {
    "age_years": "demographics.age_years",
    "gender": "demographics.sex",
    "race": "demographics.race_ethnicity",
}


# --------------------------------------------------------------------------- build
def _features(root: Path, model_dir: str) -> list[str]:
    meta = json.loads((root / "models" / model_dir / "metadata.json").read_text(encoding="utf-8"))
    if "features" in meta:
        return list(meta["features"]["numeric"]) + list(meta["features"]["categorical"])
    return list(meta["predictors"])


def _api_alternatives(module: str, feature: str) -> list[list[str]]:
    """Friendly field alternatives that give one model feature."""
    if module == "C":
        if feature in C_DERIVED:
            return C_DERIVED[feature]
        direct = [k for k, v in c_schema.FIELD_MAP.items() if v == feature]
        if feature in c_schema.ID_FIELDS + c_schema.FREE_CATEGORY_FIELDS:
            direct = [feature]
    else:
        if feature in NHANES_DERIVED:
            return NHANES_DERIVED[feature]
        fmap = a_schema.FIELD_MAP if module == "A" else b_schema.FIELD_MAP
        direct = [k for k, v in fmap.items() if v == feature]
    if len(direct) != 1:
        raise KeyError(f"Module {module}: no input mapping for model feature {feature!r}")
    return [direct]


def _combined_id(module: str, name: str) -> str:
    if module == "C":
        return f"{ENC}.{name}"
    return next(f for f in form_layout.all_combined_fields() if f.split(".", 1)[1] == name)


def _combined_alternatives(module: str, api: list[list[str]]) -> list[list[str]]:
    out = [[_combined_id(module, n) for n in alt] for alt in api]
    if module == "C":  # the demographics value the form asks comes first (error location)
        out = [
            [C_FROM_DEMOGRAPHICS[n]] for alt in api for n in alt if n in C_FROM_DEMOGRAPHICS
        ] + out
    return out


def _form_inputs(combined: list[list[str]], layout: form_layout.Layout) -> list[str] | None:
    """The form inputs of the first alternative the form asks; [] = the drug list gives it."""
    input_of = {f: it.id for it in layout.items for f in it.fields}
    for alt in combined:
        if all(f in input_of for f in alt):
            return list(dict.fromkeys(input_of[f] for f in alt))
    if all("medication list" in layout.derived.get(f, "") for alt in combined[:1] for f in alt):
        return []  # Module C medication summary: computed from the drug list (default "No")
    return None


def _requirements(
    root: Path, module: str, models: dict[str, str], layout: form_layout.Layout
) -> list[dict[str, Any]]:
    slots: dict[str, dict[str, Any]] = {}
    for label, model_dir in models.items():
        for feature in _features(root, model_dir):
            api = _api_alternatives(module, feature)
            # one alternative of several fields -> each field is its own requirement
            parts = [[[n]] for n in api[0]] if len(api) == 1 else [api]
            for alts in parts:
                key = json.dumps(alts)
                slot = slots.setdefault(key, {"api": alts, "features": [], "models": []})
                if feature not in slot["features"]:
                    slot["features"].append(feature)
                if label not in slot["models"]:
                    slot["models"].append(label)
    order = {fid: i for i, fid in enumerate(form_layout.input_order(layout))}
    out = []
    for slot in slots.values():
        combined = _combined_alternatives(module, slot["api"])
        form = _form_inputs(combined, layout)
        if form is None:
            raise KeyError(f"Module {module}: the form asks no input for {slot['api']}")
        req: dict[str, Any] = {
            "form": form,
            "api": slot["api"],
            "combined": combined,
            "features": slot["features"],
            "models": slot["models"],
        }
        single = slot["api"][0][0] if slot["api"] == [[slot["api"][0][0]]] else None
        if single in SKIP_IF:
            other, value = SKIP_IF[single]
            req["skip_if"] = {"field": _combined_id(module, other), "equals": value}
        out.append(req)
    big = len(order)
    out.sort(key=lambda r: min((order.get(f, big) for f in r["form"]), default=big))
    return out


def _form_inputs_of(reqs: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(f for r in reqs for f in r["form"]))


def build(root: Path) -> dict[str, Any]:
    layout = form_layout.load(root)
    out: dict[str, Any] = {"modules": {}, "research": {}}
    for module, models in SERVED.items():
        reqs = _requirements(root, module, models, layout)
        out["modules"][module] = {
            "title": TITLES[module],
            "runs_when": RUNS_WHEN[module],
            "models": models,
            "form_inputs": _form_inputs_of(reqs),
            "requirements": reqs,
        }
    for module, models in RESEARCH.items():
        reqs = _requirements(root, module, models, layout)
        served = set(_form_inputs_of(out["modules"][module]["requirements"]))
        out["research"][module] = {
            "models": models,
            "api_flags": {m: RESEARCH_FLAG[m] for m in models},
            "extra_form_inputs": [f for f in _form_inputs_of(reqs) if f not in served],
            "requirements": reqs,
        }
    # Questions that decide which modules run (configs/form_layout.yaml routing and
    # eligibility, plus age and sex): always required on the form; pregnancy only while
    # Module A could apply (not diagnosed). Not model features, so strict=true ignores them.
    routing = ["demographics.age_years", "demographics.sex", *layout.routing, *layout.eligibility]
    out["routing"] = [
        (
            {"field": f, "skip_if": {"field": "diabetes.diagnosed_diabetes", "equals": True}}
            if f == "demographics.pregnant"
            else {"field": f}
        )
        for f in dict.fromkeys(routing)
    ]
    return out


HEADER = """\
# Required inputs per module (GENERATED by scripts/build_required_fields.py; do not edit).
# Every feature of every served model (models/*/metadata.json), mapped to the inputs that feed
# it (backend/app/services/required_fields.py; derived features through their source inputs).
# A module's inputs are required only when that module will run (runs_when); research models
# add theirs only with Research view on (form) or their API flag. Each requirement:
#   form      form inputs that fill it ([] = the Module C drug list, every drug default "No")
#   api       module endpoint fields: alternatives, one of which must be given in full
#   combined  the same in combined-request field ids (section.name)
#   features / models   the model features it feeds and the models that read them
#   skip_if   not required when that answer holds (the predictors' skip rule implies a value)
# CI: python scripts/build_required_fields.py --check
"""


class _NoAliases(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def render(data: dict[str, Any]) -> str:
    body = yaml.dump(data, Dumper=_NoAliases, sort_keys=False, default_flow_style=None, width=100)
    return HEADER + body


@functools.lru_cache(maxsize=4)
def load(root: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((root / CONFIG).read_text(encoding="utf-8"))
    return data


def _inputs(reqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Requirements -> one entry per form input (models merged); the drug list is left out
    (every drug defaults to "No", so it is always answered)."""
    out: dict[str, dict[str, Any]] = {}
    for r in reqs:
        for fid in r["form"]:
            e = out.setdefault(fid, {"id": fid, "models": [], "skip_if": r.get("skip_if")})
            e["models"] += [m for m in r["models"] if m not in e["models"]]
    return list(out.values())


def frontend_copy(data: dict[str, Any]) -> dict[str, Any]:
    """What the form reads (frontend/src/generated/required_fields.json)."""
    return {
        "source": CONFIG.as_posix(),
        "modules": {
            m: {
                "title": v["title"],
                "runs_when": v["runs_when"],
                "inputs": _inputs(v["requirements"]),
            }
            for m, v in data["modules"].items()
        },
        "research": {
            m: {"models": list(v["models"]), "inputs": _inputs(v["requirements"])}
            for m, v in data["research"].items()
        },
        "routing": data["routing"],
    }


# --------------------------------------------------------------------------- checks
def _given(v: Any) -> bool:
    return v is not None and not (isinstance(v, str) and v.strip() == "")


def _skipped(req: dict[str, Any], get: Any) -> bool:
    rule = req.get("skip_if")
    return rule is not None and get(rule["field"]) is rule["equals"]


def _requirements_for(data: dict[str, Any], module: str, research_models: set[str]) -> list[Any]:
    reqs = list(data["modules"][module]["requirements"])
    extra = data["research"].get(module)
    if extra and research_models:
        seen = {json.dumps(r["api"]) for r in reqs}
        for r in extra["requirements"]:
            if set(r["models"]) & research_models and json.dumps(r["api"]) not in seen:
                reqs.append({**r, "models": [m for m in r["models"] if m in research_models]})
    return reqs


def _message(module: str, req: dict[str, Any], names: list[list[str]]) -> str:
    alts = " or ".join(" + ".join(a) for a in names)
    models = ", ".join(req["models"])
    return f"required for Module {module} ({models}): give {alts}"


def missing_api(
    data: dict[str, Any],
    module: str,
    record: dict[str, Any],
    research_models: set[str] | frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    """Field errors for one module endpoint record (friendly names), ``loc`` = [field]."""
    errors = []
    for req in _requirements_for(data, module, set(research_models)):
        if _skipped(req, lambda fid: record.get(fid.split(".", 1)[1])):
            continue
        if any(all(_given(record.get(f)) for f in alt) for alt in req["api"]):
            continue
        first = next(f for f in req["api"][0] if not _given(record.get(f)))
        errors.append(
            {"loc": [first], "msg": _message(module, req, req["api"]), "type": "missing_required"}
        )
    return errors


def missing_combined(
    data: dict[str, Any], module: str, flat: dict[str, Any]
) -> list[dict[str, Any]]:
    """Field errors for a combined request (``flat``: combined ids -> values), ``loc`` =
    [section, name]."""
    errors = []
    for req in _requirements_for(data, module, set()):
        if _skipped(req, flat.get):
            continue
        if any(all(_given(flat.get(f)) for f in alt) for alt in req["combined"]):
            continue
        first = next(f for f in req["combined"][0] if not _given(flat.get(f)))
        errors.append(
            {
                "loc": first.split(".", 1),
                "msg": _message(module, req, req["combined"]),
                "type": "missing_required",
            }
        )
    return errors


__all__ = [
    "CONFIG",
    "RESEARCH",
    "RESEARCH_FLAG",
    "SERVED",
    "build",
    "frontend_copy",
    "load",
    "missing_api",
    "missing_combined",
    "render",
]
