"""Module C predictor: 30-day readmission risk at discharge, individual and batch.

Per encounter the predictor returns one of:

- ``ok``                -- calibrated probability, a presentation risk tier
                           ("Lower risk" below the primary threshold, "Average risk" from the
                           primary up to the capacity threshold, "High risk" at or above the
                           capacity threshold) with the tier's validation readmission rate,
                           ``in_top_20_percent`` (capacity threshold), both thresholds with their
                           validation sensitivity / PPV, model version;
- ``not_applicable``    -- discharged to death or hospice (cannot be readmitted);
- ``insufficient_data`` -- a core field is missing (age, admission type, discharge disposition,
                           time in hospital, prior inpatient admissions, medications, diag 1);
- ``invalid``           -- the input failed validation (batch: per-row errors; individual:
                           ``pydantic.ValidationError`` or :class:`InputError`).

Thresholds, categories, allowed category values and IDS_mapping lookups come from the model's
metadata.json, never from hard-coded numbers.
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

from modules.early_detection.prediction.predictor import ModelIntegrityError, _clean_raw
from modules.hospital_outcome.prediction.diagnosis import DiagnosisError, diagnosis_group
from modules.hospital_outcome.prediction.schema import (
    CORE_FIELDS,
    FIELD_MAP,
    FREE_CATEGORY_FIELDS,
    ID_FIELDS,
    ModuleCInput,
    core_present,
)
from modules.hospital_outcome.training.tiers import tier_key
from shared.explainability.support import (
    ModelExplanations,
    check_batch_mode,
    compact_columns,
)
from shared.utilities.download import sha256_file
from shared.utilities.io import read_table
from shared.utilities.paths import get_project_root

LABEL = "readmit_30d"
MISSING = "Missing"
DISCLAIMER = (
    "Research prototype - not a clinical decision tool. This 30-day readmission estimate comes "
    "from 1999-2008 US hospital data (ICD-9 era); it does not replace clinical judgement or "
    "discharge planning."
)


class InputError(ValueError):
    """Input values the schema accepts but the model does not know (e.g. an unknown category)."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class LoadedModel:
    model: Any
    metadata: dict[str, Any]

    @property
    def version(self) -> str:
        return str(self.metadata["version"])

    @property
    def features(self) -> list[str]:
        f = self.metadata["features"]
        return list(f["numeric"]) + list(f["categorical"])

    @property
    def operating_points(self) -> dict[str, dict[str, Any]]:
        return dict(self.metadata["operating_points"])

    @property
    def primary_threshold(self) -> float:
        return float(self.metadata["operating_points"]["primary"]["threshold"])

    @property
    def capacity_threshold(self) -> float:
        return float(self.metadata["operating_points"]["capacity"]["threshold"])

    @property
    def reference(self) -> dict[str, Any]:
        return dict(self.metadata["input_reference"])


def load_model(model_dir: Path, verify_hash: bool = True) -> LoadedModel:
    meta = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    path = model_dir / "model.joblib"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run scripts/train_module_c.py")
    if verify_hash and sha256_file(path) != meta.get("model_sha256"):
        raise ModelIntegrityError(f"{path} does not match metadata.json (model_sha256)")
    if float(meta["operating_points"]["primary"]["threshold"]) != float(meta["threshold"]["value"]):
        raise ModelIntegrityError("primary operating point and threshold disagree in metadata")
    bounds = meta["risk_tiers"]["bounds"]
    ops = meta["operating_points"]
    if (float(bounds["primary"]), float(bounds["capacity"])) != (
        float(ops["primary"]["threshold"]),
        float(ops["capacity"]["threshold"]),
    ):
        raise ModelIntegrityError("risk tier bounds differ from the operating-point thresholds")
    return LoadedModel(joblib.load(path), meta)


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
        "risk_tier_validation_rate": None,
        "in_top_20_percent": None,
        "primary_threshold": None,
        "capacity_threshold": None,
        "primary_validation_sensitivity": None,
        "primary_validation_ppv": None,
        "capacity_validation_sensitivity": None,
        "capacity_validation_ppv": None,
        "model_version": None,
        "reasons": [],
        "missing_optional_fields": [],
        "notes": [],
        "disclaimer": DISCLAIMER,
    }
    out.update(kw)
    return out


class ModuleCPredictor:
    """Loads ``models/module_c/readmit_30d``."""

    def __init__(
        self,
        models_dir: Path | str | None = None,
        root: Path | None = None,
        verify_hash: bool = True,
    ) -> None:
        self.root = root or get_project_root()
        base = Path(models_dir) if models_dir else self.root / "models" / "module_c"
        self.m = load_model(base / LABEL, verify_hash)
        self.explanations = ModelExplanations(
            f"module_c.{LABEL}", base / LABEL, self.m.model, self.m.metadata, self.root
        )
        ref = self.m.reference
        self.categories: dict[str, list[str]] = ref["categories"]
        self.id_maps: dict[str, dict[str, str]] = ref["id_mappings"]
        self.excluded = ref["excluded_discharge"]
        supplied = set(FIELD_MAP.values()) | set(ID_FIELDS) | set(FREE_CATEGORY_FIELDS) | _DERIVED
        unknown = set(self.m.features) - supplied
        if unknown:
            raise ModelIntegrityError(f"model features not supplied by the schema: {unknown}")

    # ------------------------------------------------------------------ input handling
    def _resolve_id_field(self, name: str, value: int | str) -> str:
        """IDS_mapping ID or description -> the description the model was trained on."""
        mapping = self.id_maps[name]
        s = str(value).strip()
        if s.isdigit():
            if s not in mapping:
                raise InputError([f"{name}: unknown ID {s} (IDS_mapping)"])
            return mapping[s]
        allowed = set(self.categories.get(name, [])) | set(mapping.values())
        if s not in allowed:
            raise InputError([f"{name}: unknown value {s!r}; use an IDS_mapping ID or description"])
        return s

    def _excluded_discharge(self, value: int | str | None) -> bool:
        if value is None:
            return False
        s = str(value).strip()
        if s.isdigit():
            return int(s) in self.excluded["ids"]
        return s in self.excluded["descriptions"] or any(
            k.lower() in s.lower() for k in self.excluded["keywords"]
        )

    def _row(self, rec: ModuleCInput) -> tuple[dict[str, Any], list[str]]:
        """Model-column row; raises InputError for values the model does not know."""
        errors: list[str] = []
        notes: list[str] = []
        row: dict[str, Any] = {col: getattr(rec, f) for f, col in FIELD_MAP.items()}
        row["age_ordinal"] = rec.age_ordinal()
        for name in ID_FIELDS:
            v = getattr(rec, name)
            try:
                row[name] = None if v is None else self._resolve_id_field(name, v)
            except InputError as exc:
                errors += exc.errors
        for name in FREE_CATEGORY_FIELDS:
            v = getattr(rec, name)
            if v is None:
                row[name] = MISSING  # as in training: missing payer / specialty -> "Missing"
            elif v not in self.categories.get(name, []):
                errors.append(f"{name}: {v!r} was not seen in training data")
            else:
                row[name] = v
        if row["race"] is None:
            row["race"] = MISSING
        ref = self.m.reference
        for k in (1, 2, 3):
            try:
                g, n = diagnosis_group(
                    getattr(rec, f"diag_{k}"),
                    getattr(rec, f"diag_{k}_icd10"),
                    getattr(rec, f"diag_{k}_group"),
                    ref["icd9_groups"],
                    ref["icd9_other"],
                )
            except DiagnosisError as exc:
                errors.append(f"diag_{k}: {exc}")
                continue
            row[f"diag_{k}_group"] = g
            notes += [x for x in n if x not in notes]
        row["change"] = (
            None if rec.medication_changed is None else ("Ch" if rec.medication_changed else "No")
        )
        row["diabetesMed"] = (
            None
            if rec.on_diabetes_medication is None
            else ("Yes" if rec.on_diabetes_medication else "No")
        )
        visits = [rec.number_outpatient, rec.number_emergency, rec.number_inpatient]
        row["total_prior_visits"] = None if None in visits else sum(visits)
        if errors:
            raise InputError(errors)
        ranges = ref["numeric_ranges_train"]
        for col, r in ranges.items():
            v = row.get(col)
            if v is not None and not r["min"] <= float(v) <= r["max"]:
                notes.append(f"{col} = {v} is outside the training range {r['min']:g}-{r['max']:g}")
        return row, notes

    def _prepare(self, rec: ModuleCInput) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        if self._excluded_discharge(rec.discharge_disposition):
            return None, _status(
                "not_applicable",
                reasons=["discharged to death or hospice: 30-day readmission does not apply"],
            )
        missing = [f for f in CORE_FIELDS if not core_present(rec, f)]
        if missing:
            return None, _status(
                "insufficient_data", reasons=[f"missing core field: {f}" for f in missing]
            )
        row, notes = self._row(rec)
        optional = [
            f
            for f in ModuleCInput.model_fields
            if f not in {"patient_id", "age_band", "age_years"}
            and not f.startswith("diag_")
            and getattr(rec, f) is None
        ]
        return row, {"notes": notes, "missing": optional}

    def _frame(self, rows: list[dict[str, Any]]) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        for c in self.m.metadata["features"]["categorical"]:
            df[c] = df[c].astype(object).where(df[c].notna(), np.nan)
        for c in self.m.metadata["features"]["numeric"]:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        return df[self.m.features]

    def _score(self, rows: list[dict[str, Any]]) -> np.ndarray:
        X = self._frame(rows)
        return np.asarray(self.m.model.predict_proba(X)[:, 1], dtype=float)

    def _result(self, p: float, info: dict[str, Any]) -> dict[str, Any]:
        ops = self.m.operating_points
        tiers = self.m.metadata["risk_tiers"]
        key = tier_key(float(p), self.m.primary_threshold, self.m.capacity_threshold)
        tier_val = next(t for t in tiers["validation"] if t["tier"] == key)
        return _status(
            "ok",
            probability=round(float(p), 4),
            risk_category=tiers["names"][key],
            risk_tier_validation_rate=tier_val["observed_rate"],
            in_top_20_percent=bool(p >= self.m.capacity_threshold),
            primary_threshold=round(self.m.primary_threshold, 4),
            capacity_threshold=round(self.m.capacity_threshold, 4),
            primary_validation_sensitivity=ops["primary"]["validation"]["sensitivity"],
            primary_validation_ppv=ops["primary"]["validation"]["ppv"],
            capacity_validation_sensitivity=ops["capacity"]["validation"]["sensitivity"],
            capacity_validation_ppv=ops["capacity"]["validation"]["ppv"],
            model_version=self.m.version,
            missing_optional_fields=info["missing"],
            notes=info["notes"],
        )

    # ------------------------------------------------------------------ public API
    def predict_one(
        self, record: dict[str, Any] | ModuleCInput, explain: bool = False
    ) -> dict[str, Any]:
        """Predict one encounter. Raises ``ValidationError`` / :class:`InputError` if invalid.

        ``explain=True`` adds an ``explanation`` block to ``ok`` results only.
        """
        rec = record if isinstance(record, ModuleCInput) else ModuleCInput.model_validate(record)
        row, info = self._prepare(rec)
        if row is None:
            return {"patient_id": rec.patient_id, **info}
        out = {"patient_id": rec.patient_id, **self._result(self._score([row])[0], info)}
        if explain:
            out["explanation"] = self.explanations.blocks(self._frame([row]))[0]
        return out

    def predict_batch(self, data: pd.DataFrame | str | Path, explain: str = "none") -> BatchResult:
        """Validate and predict every row; a bad row never stops the batch.

        ``explain="top3"`` adds ``top_increasing`` / ``top_decreasing`` columns (``ok`` rows).
        """
        check_batch_mode(explain)
        df = read_table(data) if not isinstance(data, pd.DataFrame) else data
        allowed = set(ModuleCInput.model_fields)
        unknown = [c for c in df.columns if c not in allowed]
        records = df[[c for c in df.columns if c in allowed]].astype(object)
        records = records.where(pd.notna(records), None)

        out: list[dict[str, Any] | None] = [None] * len(df)
        errors: list[dict[str, Any]] = []
        pending: list[tuple[int, dict[str, Any], dict[str, Any], str | None]] = []
        for i, raw in enumerate(records.to_dict(orient="records")):
            pid = raw.get("patient_id")
            try:
                rec = ModuleCInput.model_validate(_clean_raw(_ints(raw)))
                row, info = self._prepare(rec)
            except ValidationError as exc:
                msgs = [
                    f"{'.'.join(str(x) for x in e['loc']) or 'row'}: {e['msg']}"
                    for e in exc.errors()
                ]
                errors.append({"row": i + 1, "patient_id": pid, "errors": msgs})
                out[i] = {"patient_id": pid, **_status("invalid", reasons=msgs)}
                continue
            except InputError as exc:
                errors.append({"row": i + 1, "patient_id": pid, "errors": exc.errors})
                out[i] = {"patient_id": pid, **_status("invalid", reasons=exc.errors)}
                continue
            if row is None:
                out[i] = {"patient_id": rec.patient_id, **info}
            else:
                pending.append((i, row, info, rec.patient_id))

        if pending:
            rows = [r for _, r, _, _ in pending]
            probs = self._score(rows)
            blocks = self.explanations.blocks(self._frame(rows)) if explain == "top3" else None
            for k, (i, _, info, pid) in enumerate(pending):
                res = {"patient_id": pid, **self._result(probs[k], info)}
                if blocks is not None:
                    res |= compact_columns(blocks[k])
                out[i] = res
        if explain == "top3":
            for r in out:
                if r is not None and r["status"] != "ok":
                    r |= compact_columns(None)

        results = pd.DataFrame([r for r in out if r is not None])
        results.insert(0, "row", np.arange(1, len(results) + 1))
        for col in ("reasons", "missing_optional_fields", "notes"):
            results[col] = results[col].map(lambda v: "; ".join(v) if v else "")
        summary = {
            "rows": len(results),
            "status": results["status"].value_counts().to_dict(),
            "risk_category": results["risk_category"].dropna().value_counts().to_dict(),
            "in_top_20_percent": int(results["in_top_20_percent"].eq(True).sum()),
            "ignored_columns": unknown,
            "model_version": self.m.version,
        }
        return BatchResult(results, summary, errors)


_DERIVED = {
    "age_ordinal",
    "diag_1_group",
    "diag_2_group",
    "diag_3_group",
    "change",
    "diabetesMed",
    "total_prior_visits",
}


_TEXT_FIELDS = {
    "age_band",
    "payer_code",
    "medical_specialty",
    *(f"diag_{k}{s}" for k in (1, 2, 3) for s in ("", "_icd10")),
}


def _ints(raw: dict[str, Any]) -> dict[str, Any]:
    """Spreadsheet cells -> schema types: numbers in code/text fields become strings (CSV reads
    ICD-9 "428" as 428.0); whole floats in count fields become ints (3.0 -> 3)."""
    out = {}
    for k, v in raw.items():
        if isinstance(v, np.generic):
            v = v.item()
        if isinstance(v, float) and v.is_integer() and k != "age_years":
            v = int(v)
        if k in _TEXT_FIELDS and isinstance(v, int | float) and not isinstance(v, bool):
            v = str(v)
        out[k] = v
    return out


__all__ = [
    "DISCLAIMER",
    "BatchResult",
    "InputError",
    "LoadedModel",
    "ModuleCPredictor",
    "load_model",
]
