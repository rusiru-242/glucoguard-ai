"""Module B predictor: complication-association estimates for adults with diagnosed diabetes.

Per person the predictor returns an overall ``status``:

- ``not_applicable``    -- not diagnosed with diabetes, or under 20 (no complication is scored);
- ``ok``                -- at least one complication was scored;
- ``insufficient_data`` -- eligible, but every complication lacks a core field;
- ``invalid``           -- (batch only) the row failed schema validation.

and, for each complication (kidney, cardiovascular, eye, neuropathy), its own status
(``ok`` / ``insufficient_data``), probability, risk category, threshold, validation
sensitivity / PPV and model version. A missing core field for one complication never blocks the
others. The EXPLORATORY cardiovascular-mortality model is returned only with
``include_exploratory=True``.

Thresholds, categories, core fields and versions are read from each model's metadata.json.
Derived features (duration, treatment, hypertension) are computed by the Phase 03 code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from pydantic import ValidationError

from modules.complication_intelligence.prediction.schema import (
    FIELD_MAP,
    RIDRETH3_TO_RIDRETH1,
    ModuleBInput,
    core_field_present,
)
from modules.early_detection.prediction.predictor import (
    ModelIntegrityError,
    _clean_raw,
    harmonised_features,
)
from shared.data_processing.nhanes import load_harmonisation
from shared.explainability.support import (
    ModelExplanations,
    check_batch_mode,
    compact_columns,
)
from shared.utilities.download import sha256_file
from shared.utilities.io import read_table
from shared.utilities.paths import get_project_root

COMPLICATIONS = ["kidney", "cardiovascular", "eye", "neuropathy"]
#: Model directory serving each complication. Kidney uses the reduced model (no BUN or uric
#: acid), the Phase 07 primary kidney result.
MODEL_DIRS = {
    "kidney": "kidney_reduced",
    "cardiovascular": "cardiovascular",
    "eye": "eye",
    "neuropathy": "neuropathy",
}
#: Research-only models, returned only with ``include_research_models=True``.
RESEARCH_MODELS = {"kidney_full": "kidney"}
SURVIVAL = "cardiovascular_survival"
SURVIVAL_KEY = "cardiovascular_mortality"
AGE_TOP_CODE = 80.0
MIN_AGE = 20.0
DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. These estimates describe how a "
    "profile is associated with existing complications in cross-sectional NHANES survey data. "
    "They do not diagnose a complication or predict whether one will develop; clinical "
    "assessment and tests are needed."
)
NOTES = {
    "kidney": "reduced kidney model without BUN or uric acid (the primary kidney result)",
    "neuropathy": "trained on NHANES 1999-2004 (monofilament exam); fewer inputs, older data",
    "kidney_full": (
        "research model: also uses BUN and uric acid, which are themselves kidney-function "
        "markers; not the primary kidney result"
    ),
}
_CATEGORICAL_INPUTS = ["RIAGENDR", "RIDRETH3", "RIDRETH1", "smoking_status"]


@dataclass
class LoadedModel:
    name: str
    model: Any
    metadata: dict[str, Any]

    @property
    def threshold(self) -> float:
        return float(self.metadata["threshold"]["value"])

    @property
    def categories(self) -> dict[str, str]:
        return dict(self.metadata["threshold"]["categories"])

    @property
    def version(self) -> str:
        return str(self.metadata["version"])

    @property
    def age_cap(self) -> float:
        return float(self.metadata.get("age_top_code", AGE_TOP_CODE))

    @property
    def core_fields(self) -> list[str]:
        return list(self.metadata["core_fields"])

    @property
    def features(self) -> list[str]:
        if "features" in self.metadata:
            f = self.metadata["features"]
            return list(f["numeric"]) + list(f["categorical"])
        return list(self.metadata["predictors"])


def load_model(model_dir: Path, verify_hash: bool = True) -> LoadedModel:
    meta = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    path = model_dir / "model.joblib"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run scripts/train_module_b.py")
    if verify_hash and sha256_file(path) != meta.get("model_sha256"):
        raise ModelIntegrityError(f"{path} does not match metadata.json (model_sha256)")
    return LoadedModel(meta["complication"], joblib.load(path), meta)


@dataclass
class BatchResult:
    results: pd.DataFrame
    summary: dict[str, Any]
    errors: list[dict[str, Any]] = field(default_factory=list)


def _top(status: str, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": status,
        "complications": {},
        "reasons": [],
        "missing_optional_fields": [],
        "notes": [],
        "disclaimer": DISCLAIMER,
    }
    out.update(kw)
    return out


def eligibility(rec: ModuleBInput) -> tuple[str | None, list[str]]:
    """Whole-record status: ``not_applicable`` / ``insufficient_data`` / None (go on)."""
    if rec.diagnosed_diabetes is False:
        return "not_applicable", [
            "not diagnosed with diabetes: Module B covers diagnosed patients (see Module A)"
        ]
    if rec.age_years is not None and rec.age_years < MIN_AGE:
        return "not_applicable", [f"age under {MIN_AGE:.0f}: Module B covers adults only"]
    if rec.diagnosed_diabetes is None:
        return "insufficient_data", ["missing eligibility field: diagnosed_diabetes"]
    return None, []


def _yes_no_code(v: bool | None) -> float | None:
    return None if v is None else (1.0 if v else 2.0)


def _input_notes(rec: ModuleBInput) -> list[str]:
    if rec.bmi is None and rec.height_cm and rec.weight_kg:
        return ["BMI computed from height and weight"]
    return []


def _age_note(rec: ModuleBInput, cap: float) -> list[str]:
    if rec.age_years is not None and rec.age_years > cap:
        return [f"age above {cap:.0f} treated as {cap:.0f} (NHANES top-code in training data)"]
    return []


def _to_row(rec: ModuleBInput, age_cap: float = AGE_TOP_CODE) -> dict[str, Any]:
    """Map to NHANES columns with the training-data conventions (codes for derivation).

    ``age_cap`` is the model's training-data age top-code (80 for 2011+, 85 for 1999-2004);
    diabetes duration is derived from the capped age, as in Phase 03.
    """
    row: dict[str, Any] = {}
    for friendly, col in FIELD_MAP.items():
        v = getattr(rec, friendly)
        row[col] = float(v) if isinstance(v, bool) else v
    if row["RIDAGEYR"] is not None and row["RIDAGEYR"] > age_cap:
        row["RIDAGEYR"] = age_cap
    if row["BMXBMI"] is None and rec.height_cm and rec.weight_kg:
        row["BMXBMI"] = round(rec.weight_kg / (rec.height_cm / 100) ** 2, 1)
    if row["on_bp_meds"] is None and rec.told_high_bp is False:
        row["on_bp_meds"] = 0.0  # never told -> not asked -> not on medication
    row["RIDRETH1"] = RIDRETH3_TO_RIDRETH1.get(rec.race_ethnicity) if rec.race_ethnicity else None
    row["DIQ010"] = 1.0
    row["DIQ050"] = _yes_no_code(rec.taking_insulin)
    row["DIQ070"] = _yes_no_code(rec.taking_diabetes_pills)
    if row["DID040"] is None and rec.diabetes_duration_years is not None and rec.age_years:
        # duration = age - age at diagnosis (as in Phase 03), with the top-coded age
        row["DID040"] = max(float(row["RIDAGEYR"]) - rec.diabetes_duration_years, 0.0)
    return row


class ModuleBPredictor:
    """Loads the four complication models (kidney = the reduced model).

    On request: the exploratory Cox model (``include_exploratory``) and the research-only full
    kidney model with BUN and uric acid (``include_research_models``, key ``kidney_full``).
    """

    def __init__(
        self,
        models_dir: Path | str | None = None,
        root: Path | None = None,
        verify_hash: bool = True,
        complications: list[str] | None = None,
    ) -> None:
        self.root = root or get_project_root()
        self.base = Path(models_dir) if models_dir else self.root / "models" / "module_b"
        self.verify_hash = verify_hash
        self.explanations: dict[str, ModelExplanations] = {}
        self.models = {n: self._load(n, MODEL_DIRS[n]) for n in (complications or COMPLICATIONS)}
        self._research: dict[str, LoadedModel] | None = None
        self._survival: LoadedModel | None = None
        self.harm = load_harmonisation()

    def _load(self, key: str, directory: str) -> LoadedModel:
        m = load_model(self.base / directory, self.verify_hash)
        if m.metadata.get("exploratory"):
            raise ModelIntegrityError(f"{m.name}: exploratory model loaded as a classifier")
        unknown = set(m.features) - (set(FIELD_MAP.values()) | _DERIVED)
        if unknown:
            raise ModelIntegrityError(f"{m.name}: model features not supplied: {unknown}")
        self.explanations[key] = ModelExplanations(
            f"module_b.{directory}", self.base / directory, m.model, m.metadata, self.root
        )
        return m

    @property
    def research_loaded(self) -> bool:
        return self._research is not None

    @property
    def survival_loaded(self) -> bool:
        return self._survival is not None

    @property
    def research_models(self) -> dict[str, LoadedModel]:
        """Research-only models (loaded on first request)."""
        if self._research is None:
            self._research = {k: self._load(k, d) for k, d in RESEARCH_MODELS.items()}
        return self._research

    def _active(self, include_research: bool) -> dict[str, LoadedModel]:
        return {**self.models, **(self.research_models if include_research else {})}

    @property
    def survival(self) -> LoadedModel:
        if self._survival is None:
            m = load_model(self.base / SURVIVAL, self.verify_hash)
            if not m.metadata.get("exploratory"):
                raise ModelIntegrityError(f"{SURVIVAL} must be marked exploratory")
            self._survival = m
        return self._survival

    # ---------------------------------------------------------------- features
    def _features(self, rows: list[dict[str, Any]]) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        num_cols = [c for c in df.columns if c not in _CATEGORICAL_INPUTS]
        df[num_cols] = df[num_cols].apply(pd.to_numeric, errors="coerce").astype(float)
        for c in _CATEGORICAL_INPUTS:
            df[c] = df[c].astype("string")
        return harmonised_features(df, self.harm)

    def _complication(
        self, key: str, m: LoadedModel, rec: ModuleBInput, p: float | None
    ) -> dict[str, Any]:
        missing = [f for f in m.core_fields if not core_field_present(rec, f)]
        base: dict[str, Any] = {
            "status": "insufficient_data" if missing else "ok",
            "label": m.metadata["label"],
            "probability": None,
            "risk_category": None,
            "threshold": round(m.threshold, 4),
            "validation_sensitivity": m.metadata["validation_at_threshold"]["sensitivity"],
            "validation_ppv": m.metadata["validation_at_threshold"]["ppv"],
            "model_version": m.version,
            "reasons": [f"missing core field: {f}" for f in missing],
            "notes": ([NOTES[key]] if key in NOTES else []) + _age_note(rec, m.age_cap),
        }
        if key in RESEARCH_MODELS:
            base["research_model"] = True
        if not missing and p is not None:
            cats = m.categories
            base["probability"] = round(float(p), 4)
            base["risk_category"] = cats["positive"] if p >= m.threshold else cats["negative"]
        return base

    def _exploratory(self, rec: ModuleBInput, X: pd.DataFrame, k: int) -> dict[str, Any]:
        m = self.survival
        missing = [f for f in m.core_fields if not core_field_present(rec, f)]
        horizon = float(m.metadata["preregistered_rules"]["horizon_months"])
        out: dict[str, Any] = {
            "status": "insufficient_data" if missing else "ok",
            "exploratory": True,
            "outcome": "cardiovascular death",
            "horizon_months": horizon,
            "probability": None,
            "model_version": m.version,
            "events": m.metadata["events"],
            "reasons": [f"missing core field: {f}" for f in missing],
            "notes": [m.metadata["disclaimer"], *_age_note(rec, m.age_cap)],
        }
        if not missing:
            out["probability"] = round(float(m.model.risk_at_horizon(X.iloc[[k]], horizon)[0]), 4)
        return out

    def _score(
        self,
        recs: list[ModuleBInput],
        include_exploratory: bool,
        explain: bool = False,
        include_research: bool = False,
    ) -> list[dict[str, dict[str, Any]]]:
        active = self._active(include_research)
        frames: dict[float, pd.DataFrame] = {}

        def features(cap: float) -> pd.DataFrame:  # one feature table per age top-code
            if cap not in frames:
                frames[cap] = self._features([_to_row(r, cap) for r in recs])
            return frames[cap]

        probs = {
            n: m.model.predict_proba(features(m.age_cap)[m.features])[:, 1]
            for n, m in active.items()
        }
        X_surv = features(self.survival.age_cap) if include_exploratory else None
        blocks: dict[str, dict[int, dict[str, Any]]] = {}
        if explain:  # only complications that get a probability are explained
            for n, m in active.items():
                ok = [
                    k
                    for k, r in enumerate(recs)
                    if all(core_field_present(r, f) for f in m.core_fields)
                ]
                X = features(m.age_cap)[m.features].iloc[ok]
                blocks[n] = dict(zip(ok, self.explanations[n].blocks(X), strict=True))
        out = []
        for k, rec in enumerate(recs):
            comps = {n: self._complication(n, m, rec, probs[n][k]) for n, m in active.items()}
            for n, c in comps.items():
                if explain and c["status"] == "ok":
                    c["explanation"] = blocks[n][k]
            extra = {SURVIVAL_KEY: self._exploratory(rec, X_surv, k)} if X_surv is not None else {}
            out.append({"complications": comps, "exploratory": extra})
        return out

    def _finish(
        self, rec: ModuleBInput, scored: dict[str, Any], notes: list[str], include: bool
    ) -> dict[str, Any]:
        comps = scored["complications"]
        any_ok = any(c["status"] == "ok" for c in comps.values())
        missing = [
            f
            for f in ModuleBInput.model_fields
            if f not in {"patient_id", "diagnosed_diabetes"} and getattr(rec, f) is None
        ]
        res = _top(
            "ok" if any_ok else "insufficient_data",
            complications=comps,
            missing_optional_fields=missing,
            notes=notes,
        )
        if include:
            res["exploratory"] = scored["exploratory"]
        return res

    # ---------------------------------------------------------------- public API
    def predict_one(
        self,
        record: dict[str, Any] | ModuleBInput,
        include_exploratory: bool = False,
        explain: bool = False,
        include_research_models: bool = False,
    ) -> dict[str, Any]:
        """Predict for one person. Invalid input raises ``pydantic.ValidationError``.

        ``explain=True`` adds an ``explanation`` block to every complication whose status is
        ``ok`` (never to the exploratory survival model). ``include_research_models=True``
        adds ``complications.kidney_full`` (the full kidney model with BUN and uric acid).
        """
        rec = record if isinstance(record, ModuleBInput) else ModuleBInput.model_validate(record)
        status, reasons = eligibility(rec)
        if status:
            return {"patient_id": rec.patient_id, **_top(status, reasons=reasons)}
        scored = self._score([rec], include_exploratory, explain, include_research_models)[0]
        return {
            "patient_id": rec.patient_id,
            **self._finish(rec, scored, _input_notes(rec), include_exploratory),
        }

    def predict_batch(
        self,
        data: pd.DataFrame | str | Path,
        include_exploratory: bool = False,
        explain: str = "none",
        include_research_models: bool = False,
    ) -> BatchResult:
        """Validate and predict every row; a bad row never stops the batch.

        Results are flattened: one row per input row with ``<complication>_status``,
        ``_probability``, ``_risk_category``, ``_threshold`` and ``_model_version`` columns.
        ``explain="top3"`` adds ``<complication>_top_increasing`` / ``_top_decreasing``;
        ``include_research_models=True`` adds the ``kidney_full_*`` columns.
        """
        check_batch_mode(explain)
        active = self._active(include_research_models)
        df = read_table(data) if not isinstance(data, pd.DataFrame) else data
        allowed = set(ModuleBInput.model_fields)
        unknown = [c for c in df.columns if c not in allowed]
        records = df[[c for c in df.columns if c in allowed]].astype(object)
        records = records.where(pd.notna(records), None)

        out: list[dict[str, Any] | None] = [None] * len(df)
        errors: list[dict[str, Any]] = []
        pending: list[tuple[int, ModuleBInput]] = []
        for i, raw in enumerate(records.to_dict(orient="records")):
            pid = raw.get("patient_id")
            try:
                rec = ModuleBInput.model_validate(_clean_raw(raw))
            except ValidationError as exc:
                msgs = [
                    f"{'.'.join(str(x) for x in e['loc']) or 'row'}: {e['msg']}"
                    for e in exc.errors()
                ]
                errors.append({"row": i + 1, "patient_id": pid, "errors": msgs})
                out[i] = {"patient_id": pid, **_top("invalid", reasons=msgs)}
                continue
            status, reasons = eligibility(rec)
            if status:
                out[i] = {"patient_id": rec.patient_id, **_top(status, reasons=reasons)}
                continue
            pending.append((i, rec))

        if pending:
            scored = self._score(
                [rec for _, rec in pending],
                include_exploratory,
                explain == "top3",
                include_research_models,
            )
            for (i, rec), s in zip(pending, scored, strict=True):
                out[i] = {
                    "patient_id": rec.patient_id,
                    **self._finish(rec, s, _input_notes(rec), include_exploratory),
                }

        flat = [
            _flatten(r, list(active), include_exploratory, explain == "top3")
            for r in out
            if r is not None
        ]
        results = pd.DataFrame(flat)
        results.insert(0, "row", np.arange(1, len(results) + 1))
        summary: dict[str, Any] = {
            "rows": len(results),
            "status": results["status"].value_counts().to_dict(),
            "ignored_columns": unknown,
            "complications": {
                n: {
                    "status": results[f"{n}_status"].dropna().value_counts().to_dict(),
                    "risk_category": results[f"{n}_risk_category"]
                    .dropna()
                    .value_counts()
                    .to_dict(),
                    "model_version": m.version,
                }
                for n, m in active.items()
            },
        }
        return BatchResult(results, summary, errors)


_DERIVED = {"hypertension", "diabetes_duration", "diabetes_treatment", "RIDRETH1"}
_FLAT_KEYS = ["status", "probability", "risk_category", "threshold", "model_version"]


def _flatten(
    r: dict[str, Any], names: list[str], include: bool, explain: bool = False
) -> dict[str, Any]:
    flat: dict[str, Any] = {"patient_id": r.get("patient_id"), "status": r["status"]}
    for n in names:
        c = r["complications"].get(n, {})
        for k in _FLAT_KEYS:
            flat[f"{n}_{k}"] = c.get(k)
        flat[f"{n}_reasons"] = "; ".join(c.get("reasons", []))
        flat[f"{n}_notes"] = "; ".join(c.get("notes", []))
        if explain:
            flat |= compact_columns(c.get("explanation"), f"{n}_")
    if include:
        e = (r.get("exploratory") or {}).get(SURVIVAL_KEY, {})
        flat[f"{SURVIVAL_KEY}_status"] = e.get("status")
        flat[f"{SURVIVAL_KEY}_probability"] = e.get("probability")
        flat[f"{SURVIVAL_KEY}_exploratory"] = True
    for col in ("reasons", "missing_optional_fields", "notes"):
        flat[col] = "; ".join(r.get(col, []))
    flat["disclaimer"] = r["disclaimer"]
    return flat


__all__ = [
    "COMPLICATIONS",
    "MODEL_DIRS",
    "RESEARCH_MODELS",
    "DISCLAIMER",
    "BatchResult",
    "LoadedModel",
    "ModuleBPredictor",
    "eligibility",
    "load_model",
]
