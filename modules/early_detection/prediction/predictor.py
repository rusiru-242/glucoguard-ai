"""Module A predictor: individual (dict) and batch (DataFrame / CSV / Excel) screening.

For each person the predictor returns one of:

- ``ok``                -- probability, risk category, threshold, model version and the
                           ``recommend_lab_test`` flag (with its display text) from the
                           secondary (undiagnosed-diabetes) model;
- ``not_applicable``    -- under 20, pregnant, or already diagnosed / treated for diabetes;
- ``insufficient_data`` -- a core field is missing (age, sex, BMI or waist, systolic BP);
- ``invalid``           -- (batch only) the row failed schema validation; errors are listed.

Thresholds, categories and model versions are read from each model's metadata.json, never
hard-coded. Derived features are computed by the same Phase 03 code used for training.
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

from modules.early_detection.prediction.schema import FIELD_MAP, ModuleAInput
from shared.data_processing.nhanes import (
    derive_features,
    label_categoricals,
    load_harmonisation,
)
from shared.explainability.support import (
    ModelExplanations,
    check_batch_mode,
    compact_columns,
)
from shared.utilities.download import sha256_file
from shared.utilities.io import read_table
from shared.utilities.paths import get_project_root

PRIMARY = "elevated_risk"
SECONDARY = "undiagnosed_diabetes"
AGE_TOP_CODE = 80.0  # NHANES top-codes age at 80; the model never saw older ages
MIN_AGE = 20.0
DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. This screening estimate does not "
    "diagnose diabetes or prediabetes; an HbA1c or glucose test by a clinician is needed."
)


class ModelIntegrityError(RuntimeError):
    """The saved model does not match its metadata (hash or features)."""


@dataclass
class LoadedModel:
    label: str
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
    def flag(self) -> dict[str, Any]:
        """User-facing flag from metadata (secondary model); empty if the model sets none."""
        return dict(self.metadata.get("flag") or {})

    @property
    def features(self) -> list[str]:
        f = self.metadata["features"]
        return list(f["numeric"]) + list(f["categorical"])


def load_model(label_dir: Path, root: Path, verify_hash: bool = True) -> LoadedModel:
    meta = json.loads((label_dir / "metadata.json").read_text(encoding="utf-8"))
    path = label_dir / "model.joblib"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run scripts/train_module_a.py")
    if verify_hash and sha256_file(path) != meta.get("model_sha256"):
        raise ModelIntegrityError(f"{path} does not match metadata.json (model_sha256)")
    return LoadedModel(meta["label"], joblib.load(path), meta)


@dataclass
class BatchResult:
    results: pd.DataFrame
    summary: dict[str, Any]
    errors: list[dict[str, Any]] = field(default_factory=list)


def _status(status: str, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": status,
        "probability": None,
        "risk_category": None,
        "threshold": None,
        "model_version": None,
        "recommend_lab_test": None,
        "recommend_lab_test_text": None,
        "undiagnosed_diabetes_probability": None,
        "undiagnosed_diabetes_threshold": None,
        "secondary_model_version": None,
        "reasons": [],
        "missing_optional_fields": [],
        "notes": [],
        "disclaimer": DISCLAIMER,
    }
    out.update(kw)
    return out


def eligibility(rec: ModuleAInput) -> tuple[str | None, list[str]]:
    """``("not_applicable" | "insufficient_data" | None, reasons)``."""
    reasons = []
    if rec.age_years is not None and rec.age_years < MIN_AGE:
        reasons.append(f"age under {MIN_AGE:.0f}: Module A covers adults only")
    if rec.pregnant:
        reasons.append("pregnant: excluded from the screening cohort")
    if rec.diagnosed_diabetes:
        reasons.append("already diagnosed with diabetes: screening does not apply (see Module B)")
    if rec.taking_diabetes_medication:
        reasons.append("taking insulin or diabetes pills: screening does not apply")
    if reasons:
        return "not_applicable", reasons

    missing = []
    if rec.age_years is None:
        missing.append("age_years")
    if rec.sex is None:
        missing.append("sex")
    has_bmi = rec.bmi is not None or (rec.height_cm is not None and rec.weight_kg is not None)
    if not has_bmi and rec.waist_cm is None:
        missing.append("bmi (or height_cm + weight_kg) or waist_cm")
    if rec.systolic_bp is None:
        missing.append("systolic_bp")
    if missing:
        return "insufficient_data", [f"missing core field: {m}" for m in missing]
    return None, []


def _to_row(rec: ModuleAInput) -> tuple[dict[str, Any], list[str]]:
    """Map to NHANES columns, applying the same conventions as the training data."""
    notes = []
    row: dict[str, Any] = {}
    for friendly, col in FIELD_MAP.items():
        v = getattr(rec, friendly)
        row[col] = float(v) if isinstance(v, bool) else v
    if row["RIDAGEYR"] is not None and row["RIDAGEYR"] > AGE_TOP_CODE:
        row["RIDAGEYR"] = AGE_TOP_CODE
        notes.append("age above 80 treated as 80 (NHANES top-code)")
    if row["BMXBMI"] is None and rec.height_cm and rec.weight_kg:
        row["BMXBMI"] = round(rec.weight_kg / (rec.height_cm / 100) ** 2, 1)
        notes.append("BMI computed from height and weight")
    # Harmonised skip patterns (configs/nhanes_harmonisation.yaml):
    if row["on_bp_meds"] is None and rec.told_high_bp is False:
        row["on_bp_meds"] = 0.0  # never told -> not asked -> not on medication
    if rec.drank_alcohol_past_year is False:
        row["drinks_per_day"] = 0.0
    elif rec.drank_alcohol_past_year is None:
        row["drinks_per_day"] = None
    return row, notes


class ModuleAPredictor:
    """Loads the primary and secondary Module A models from ``models/module_a``."""

    def __init__(
        self,
        models_dir: Path | str | None = None,
        root: Path | None = None,
        verify_hash: bool = True,
    ) -> None:
        self.root = root or get_project_root()
        base = Path(models_dir) if models_dir else self.root / "models" / "module_a"
        self.primary = load_model(base / PRIMARY, self.root, verify_hash)
        self.secondary = load_model(base / SECONDARY, self.root, verify_hash)
        self.explanations = {
            m.label: ModelExplanations(
                f"module_a.{m.label}", base / m.label, m.model, m.metadata, self.root
            )
            for m in (self.primary, self.secondary)
        }
        self.harm = load_harmonisation()
        if self.secondary.flag.get("name") != "recommend_lab_test":
            raise ModelIntegrityError(
                f"{SECONDARY} metadata must define the recommend_lab_test flag; retrain"
            )
        for m in (self.primary, self.secondary):
            unknown = set(m.features) - set(FIELD_MAP.values()) - _DERIVED
            if unknown:
                raise ModelIntegrityError(f"{m.label}: model features not supplied: {unknown}")

    # ---------------------------------------------------------------- features
    def _features(self, rows: list[dict[str, Any]]) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        num_cols = [c for c in df.columns if c not in _CATEGORICAL_INPUTS]
        df[num_cols] = df[num_cols].apply(pd.to_numeric, errors="coerce").astype(float)
        for c in _CATEGORICAL_INPUTS:
            df[c] = df[c].astype("string")
        return harmonised_features(df, self.harm)

    def _score(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        p1 = self.primary.model.predict_proba(X[self.primary.features])[:, 1]
        p2 = self.secondary.model.predict_proba(X[self.secondary.features])[:, 1]
        return p1, p2

    def _result(self, p1: float, p2: float, notes: list[str], missing: list[str]) -> dict[str, Any]:
        cats = self.primary.categories
        flagged = bool(p2 >= self.secondary.threshold)
        return _status(
            "ok",
            probability=round(float(p1), 4),
            risk_category=cats["positive"] if p1 >= self.primary.threshold else cats["negative"],
            threshold=round(self.primary.threshold, 4),
            model_version=self.primary.version,
            recommend_lab_test=flagged,
            recommend_lab_test_text=self.secondary.flag["display"] if flagged else None,
            undiagnosed_diabetes_probability=round(float(p2), 4),
            undiagnosed_diabetes_threshold=round(self.secondary.threshold, 4),
            secondary_model_version=self.secondary.version,
            missing_optional_fields=missing,
            notes=notes,
        )

    def _prepare(self, rec: ModuleAInput) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """``(row, partial_result)``; row is None when no prediction is made."""
        status, reasons = eligibility(rec)
        if status:
            return None, _status(status, reasons=reasons)
        row, notes = _to_row(rec)
        missing = [f for f, c in FIELD_MAP.items() if row.get(c) is None]
        return row, {"notes": notes, "missing": missing}

    # ---------------------------------------------------------------- public API
    def _explain(self, X: pd.DataFrame) -> dict[str, list[dict[str, Any]]]:
        return {label: e.blocks(X) for label, e in self.explanations.items()}

    def predict_one(
        self, record: dict[str, Any] | ModuleAInput, explain: bool = False
    ) -> dict[str, Any]:
        """Predict for one person. Invalid input raises ``pydantic.ValidationError``.

        ``explain=True`` adds ``explanation`` (elevated-risk model) and
        ``lab_test_explanation`` (lab-test prompt model) to ``ok`` results only.
        """
        rec = record if isinstance(record, ModuleAInput) else ModuleAInput.model_validate(record)
        row, info = self._prepare(rec)
        if row is None:
            return {"patient_id": rec.patient_id, **info}
        X = self._features([row])
        p1, p2 = self._score(X)
        out = {
            "patient_id": rec.patient_id,
            **self._result(p1[0], p2[0], info["notes"], info["missing"]),
        }
        if explain:
            blocks = self._explain(X)
            out["explanation"] = blocks[PRIMARY][0]
            out["lab_test_explanation"] = blocks[SECONDARY][0]
        return out

    def predict_batch(self, data: pd.DataFrame | str | Path, explain: str = "none") -> BatchResult:
        """Validate and predict every row; a bad row never stops the batch.

        ``explain="top3"`` adds compact top-3 columns (``top_increasing``, ``top_decreasing``
        for the elevated-risk model, ``lab_test_top_*`` for the lab-test model) to ``ok`` rows.
        """
        check_batch_mode(explain)
        df = read_table(data) if not isinstance(data, pd.DataFrame) else data
        allowed = set(ModuleAInput.model_fields)
        unknown = [c for c in df.columns if c not in allowed]
        records = df[[c for c in df.columns if c in allowed]].astype(object)
        records = records.where(pd.notna(records), None)

        out: list[dict[str, Any] | None] = [None] * len(df)
        errors: list[dict[str, Any]] = []
        pending: list[tuple[int, dict[str, Any], dict[str, Any], str | None]] = []
        for i, raw in enumerate(records.to_dict(orient="records")):
            pid = raw.get("patient_id")
            try:
                rec = ModuleAInput.model_validate(_clean_raw(raw))
            except ValidationError as exc:
                msgs = [
                    f"{'.'.join(str(x) for x in e['loc']) or 'row'}: {e['msg']}"
                    for e in exc.errors()
                ]
                errors.append({"row": i + 1, "patient_id": pid, "errors": msgs})
                out[i] = {"patient_id": pid, **_status("invalid", reasons=msgs)}
                continue
            row, info = self._prepare(rec)
            if row is None:
                out[i] = {"patient_id": rec.patient_id, **info}
            else:
                pending.append((i, row, info, rec.patient_id))

        if pending:
            X = self._features([r for _, r, _, _ in pending])
            p1, p2 = self._score(X)
            blocks = self._explain(X) if explain == "top3" else None
            for k, (i, _, info, pid) in enumerate(pending):
                res = {
                    "patient_id": pid,
                    **self._result(p1[k], p2[k], info["notes"], info["missing"]),
                }
                if blocks is not None:
                    res |= compact_columns(blocks[PRIMARY][k])
                    res |= compact_columns(blocks[SECONDARY][k], "lab_test_")
                out[i] = res
        if explain == "top3":
            for r in out:
                if r is not None and r["status"] != "ok":
                    r |= compact_columns(None) | compact_columns(None, "lab_test_")

        results = pd.DataFrame([r for r in out if r is not None])
        results.insert(0, "row", np.arange(1, len(results) + 1))
        for col in ("reasons", "missing_optional_fields", "notes"):
            results[col] = results[col].map(lambda v: "; ".join(v) if v else "")
        summary = {
            "rows": len(results),
            "status": results["status"].value_counts().to_dict(),
            "risk_category": results["risk_category"].dropna().value_counts().to_dict(),
            "recommend_lab_test": int(results["recommend_lab_test"].eq(True).sum()),
            "ignored_columns": unknown,
            "model_version": self.primary.version,
            "secondary_model_version": self.secondary.version,
        }
        return BatchResult(results, summary, errors)


_CATEGORICAL_INPUTS = ["RIAGENDR", "RIDRETH3", "DMDEDUC2", "smoking_status"]
_DERIVED = {"waist_height_ratio", "non_hdl", "hypertension", "bmi_category", "age_group"}


def harmonised_features(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    """Derived features exactly as in Phase 03: derive on NHANES codes, then label them.

    Inputs carry readable categories (e.g. ``"female"``); they are mapped back to the NHANES
    codes, ``derive_features`` runs as it did when the training tables were built, and
    ``label_categoricals`` restores the readable labels.
    """
    df = df.copy()
    labels = harm.get("categorical_labels") or {}
    for col, mapping in labels.items():
        if col in df.columns:
            inverse = {str(v): float(k) for k, v in mapping.items()}
            df[col] = df[col].astype("string").map(inverse).astype(float)
    df = derive_features(df, harm)
    return label_categoricals(df, harm)


def _clean_raw(raw: dict[str, Any]) -> dict[str, Any]:
    """Spreadsheet cells -> Python values (strip strings, empty -> None, numpy -> python)."""
    out = {}
    for k, v in raw.items():
        if isinstance(v, np.generic):
            v = v.item()
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                v = None
        if k == "patient_id" and v is not None:
            v = str(v)
        out[k] = v
    return out


__all__ = [
    "DISCLAIMER",
    "BatchResult",
    "ModelIntegrityError",
    "ModuleAPredictor",
    "eligibility",
    "harmonised_features",
    "load_model",
    "read_table",
]
