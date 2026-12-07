"""Batch scoring of one chunk of rows: predictor calls, explanation modes, combined routing.

No model logic: every probability, category, status and explanation comes from the predictors'
``predict_batch``. This module only selects rows, merges columns and renumbers rows.

Explanation modes:

- ``none``      -- no explanation columns;
- ``all``       -- the predictors' ``explain="top3"`` output for every row;
- ``high_risk`` -- the same columns, filled only where the predictor put the row in the
  positive / high category read from model metadata: A ``risk_category`` positive (primary
  explanation) and ``recommend_lab_test`` (lab-test explanation); B each complication whose
  ``risk_category`` is positive; C the "High risk" tier. Other cells are empty.

Uploads stay lenient: an empty required input is imputed and that estimate is less certain.
The job summary counts, per module, the rows the module scored (``ok`` or
``insufficient_data``) that lacked at least one required input (configs/required_fields.yaml;
served models only).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services import required_fields as rf
from backend.app.services.combined import (
    NO_ENCOUNTER_REASON,
    module_a_record,
    module_b_record,
    module_c_record,
)
from backend.app.services.registry import ModelRegistry
from backend.app.services.templates import ENCOUNTER_PREFIX
from shared.utilities.paths import get_project_root

EXPLAIN_MODES = ("none", "high_risk", "all")
MODULE_CODES = {
    "early-detection": "A",
    "complications": "B",
    "readmission": "C",
    "combined": "combined",
}
COMBINED_PREFIX = {"A": "a_", "B": "b_", "C": "c_"}


@dataclass
class ChunkResult:
    results: pd.DataFrame
    errors: list[dict[str, Any]] = field(default_factory=list)
    #: module code -> rows scored without every required input (job summary)
    missing_required: dict[str, int] = field(default_factory=dict)


SCORED = ("ok", "insufficient_data")


def _none(v: Any) -> Any:
    if v is None or v is pd.NA:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    if isinstance(v, np.generic):
        return v.item()
    return v


def _top_cols_of(cols: list[str]) -> list[str]:
    return [c for c in cols if c.endswith(("top_increasing", "top_decreasing"))]


_LAYOUTS: dict[tuple[int, str, str, str], list[str]] = {}


def layout(reg: ModelRegistry, code: str, explain: str, options: dict[str, Any]) -> list[str]:
    """Result columns of a module's ``predict_batch`` (probed once with one blank row)."""
    key = (id(reg), code, explain, repr(sorted(options.items())))
    if key not in _LAYOUTS:
        probe = _predict(reg, code, pd.DataFrame([{"patient_id": None}]), explain, options)
        _LAYOUTS[key] = list(probe.results.columns)
    return _LAYOUTS[key]


def _predict(
    reg: ModelRegistry, code: str, df: pd.DataFrame, explain: str, options: dict[str, Any]
) -> Any:
    if code == "A":
        return reg.a.predict_batch(df, explain=explain)
    if code == "B":
        reg.ensure_research(
            bool(options.get("include_research_models")), bool(options.get("include_exploratory"))
        )
        return reg.b.predict_batch(
            df,
            explain=explain,
            include_exploratory=bool(options.get("include_exploratory")),
            include_research_models=bool(options.get("include_research_models")),
        )
    if code == "C":
        return reg.c.predict_batch(df, explain=explain)
    raise KeyError(code)


def _high_risk_masks(reg: ModelRegistry, code: str, res: pd.DataFrame) -> dict[str, pd.Series]:
    """Explanation column prefix -> rows that get it (``""`` = the module's main columns)."""
    cats = reg.high_risk_categories()
    if code == "A":
        return {
            "": res["risk_category"].eq(cats["A"]),
            "lab_test_": res["recommend_lab_test"].eq(True),
        }
    if code == "B":
        names = [c[: -len("_risk_category")] for c in res.columns if c.endswith("_risk_category")]
        return {f"{n}_": res[f"{n}_risk_category"].eq(cats[f"B.{n}"]) for n in names}
    return {"": res["risk_category"].eq(cats["C"])}


def run_module(
    reg: ModelRegistry, code: str, df: pd.DataFrame, explain: str, options: dict[str, Any]
) -> ChunkResult:
    """Score ``df`` (one module's input columns) with the module predictor."""
    if explain not in EXPLAIN_MODES:
        raise ValueError(f"explain must be one of {EXPLAIN_MODES}")
    if explain == "all":
        out = _predict(reg, code, df, "top3", options)
        return ChunkResult(out.results, out.errors)
    base = _predict(reg, code, df, "none", options)
    res = base.results
    if explain == "none" or len(df) == 0:
        return ChunkResult(res, base.errors)
    masks = _high_risk_masks(reg, code, res)
    rows = np.flatnonzero(np.logical_or.reduce([m.to_numpy(dtype=bool) for m in masks.values()]))
    cols = layout(reg, code, "top3", options)
    res = res.reindex(columns=cols).astype({c: object for c in _top_cols_of(cols)})
    if len(rows):
        sub = _predict(reg, code, df.iloc[rows].reset_index(drop=True), "top3", options).results
        for prefix, mask in masks.items():
            keep = mask.to_numpy(dtype=bool)[rows]
            for d in ("top_increasing", "top_decreasing"):
                col = f"{prefix}{d}"
                if col in sub.columns and keep.any():
                    res.loc[rows[keep], col] = sub[col].to_numpy(dtype=object)[keep]
    return ChunkResult(res, base.errors)


# ---------------------------------------------------------------------- combined
def combined_flats(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Template rows -> flat combined records (encounter fields under ``encounter``)."""
    flats = []
    for raw in df.to_dict(orient="records"):
        row = {k: _none(v) for k, v in raw.items()}
        if isinstance(row.get("patient_id"), str) and row["patient_id"] == "":
            row["patient_id"] = None
        enc = {
            k[len(ENCOUNTER_PREFIX) :]: v for k, v in row.items() if k.startswith(ENCOUNTER_PREFIX)
        }
        present = any(
            v is not None and not (isinstance(v, str) and v.strip() == "") for v in enc.values()
        )
        flat = {k: v for k, v in row.items() if not k.startswith(ENCOUNTER_PREFIX)}
        flat["encounter"] = enc if present else None
        flats.append(flat)
    return flats


def _prefixed(res: pd.DataFrame, prefix: str) -> pd.DataFrame:
    return res.drop(columns=["row", "patient_id"]).add_prefix(prefix)


def run_combined(
    reg: ModelRegistry, df: pd.DataFrame, explain: str, options: dict[str, Any]
) -> ChunkResult:
    flats = combined_flats(df)
    n = len(flats)
    a = run_module(reg, "A", pd.DataFrame([module_a_record(f) for f in flats]), explain, options)
    b = run_module(reg, "B", pd.DataFrame([module_b_record(f) for f in flats]), explain, options)
    c_idx = [i for i, f in enumerate(flats) if f["encounter"] is not None]
    c_frame = pd.DataFrame([module_c_record(flats[i]) for i in c_idx])
    c = run_module(reg, "C", c_frame, explain, options) if c_idx else None

    out = pd.DataFrame(
        {"row": np.arange(1, n + 1), "patient_id": [f.get("patient_id") for f in flats]}
    )
    out = pd.concat([out, _prefixed(a.results, "a_"), _prefixed(b.results, "b_")], axis=1)
    if c is not None:
        cres = _prefixed(c.results, "c_")
        cres.index = c_idx
        cres = cres.reindex(range(n))
    else:
        c_mode = "none" if explain == "none" else "top3"
        cols = [c for c in layout(reg, "C", c_mode, options) if c not in ("row", "patient_id")]
        cres = pd.DataFrame(index=range(n), columns=[f"c_{c}" for c in cols])
    missing = [i for i in range(n) if i not in set(c_idx)]
    cres = cres.astype(object)
    cres.loc[missing, "c_status"] = "not_applicable"
    cres.loc[missing, "c_reasons"] = NO_ENCOUNTER_REASON
    out = pd.concat([out, cres], axis=1)
    errors = (
        [{**e, "module": "A"} for e in a.errors]
        + [{**e, "module": "B"} for e in b.errors]
        + [{**e, "row": c_idx[e["row"] - 1] + 1, "module": "C"} for e in (c.errors if c else [])]
    )
    return ChunkResult(out, errors)


def _section_of() -> dict[str, str]:
    from backend.app.schemas.combined import SECTIONS

    return {f: s for s, fields in SECTIONS.items() for f in fields}


def _missing_rows(code: str, df: pd.DataFrame, res: pd.DataFrame) -> dict[str, int]:
    """Rows each module scored although a required input was empty."""
    data = rf.load(get_project_root())
    out: dict[str, int] = {}
    if code != "combined":
        status = res["status"].to_numpy()
        n = 0
        for i, raw in enumerate(df.to_dict(orient="records")):
            if status[i] in SCORED:
                rec = {k: _none(v) for k, v in raw.items()}
                n += bool(rf.missing_api(data, code, rec))
        return {code: n}
    sections = _section_of()
    for i, flat in enumerate(combined_flats(df)):
        ids = {f"{sections[k]}.{k}": v for k, v in flat.items() if k in sections}
        ids |= {f"hospital_encounter.{k}": v for k, v in (flat["encounter"] or {}).items()}
        for m, p in COMBINED_PREFIX.items():
            if res[f"{p}status"].iloc[i] in SCORED:
                out[m] = out.get(m, 0) + bool(rf.missing_combined(data, m, ids))
            else:
                out.setdefault(m, 0)
    return out


def run_chunk(
    reg: ModelRegistry,
    module: str,
    df: pd.DataFrame,
    explain: str,
    options: dict[str, Any],
    offset: int = 0,
) -> ChunkResult:
    """Score rows ``offset+1 .. offset+len(df)`` of an upload; ``row`` numbers are file rows."""
    code = MODULE_CODES[module]
    df = df.reset_index(drop=True)
    res = (
        run_combined(reg, df, explain, options)
        if code == "combined"
        else run_module(reg, code, df, explain, options)
    )
    res.missing_required = _missing_rows(code, df, res.results)
    res.results["row"] = res.results["row"].astype(int) + offset
    for e in res.errors:
        e["row"] = int(e["row"]) + offset
    return res


# ---------------------------------------------------------------------- counts and summary
def _counts(s: pd.Series) -> dict[str, int]:
    return {str(k): int(v) for k, v in s.dropna().value_counts().items()}


def status_counts(module: str, res: pd.DataFrame) -> dict[str, Any]:
    code = MODULE_CODES[module]
    if code != "combined":
        return _counts(res["status"])
    return {m: _counts(res[f"{p}status"]) for m, p in COMBINED_PREFIX.items()}


def _module_summary(code: str, res: pd.DataFrame, p: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {"status": _counts(res[f"{p}status"])}
    if code == "A":
        out["risk_category"] = _counts(res[f"{p}risk_category"])
        out["recommend_lab_test"] = int(res[f"{p}recommend_lab_test"].eq(True).sum())
    elif code == "B":
        names = [
            c[len(p) : -len("_risk_category")]
            for c in res.columns
            if c.startswith(p) and c.endswith("_risk_category")
        ]
        out["complications"] = {
            n: {
                "status": _counts(res[f"{p}{n}_status"]),
                "risk_category": _counts(res[f"{p}{n}_risk_category"]),
            }
            for n in names
        }
    else:
        out["risk_category"] = _counts(res[f"{p}risk_category"])
        out["in_top_20_percent"] = int(res[f"{p}in_top_20_percent"].eq(True).sum())
    return out


def summary(
    module: str, res: pd.DataFrame, missing_required: dict[str, int] | None = None
) -> dict[str, Any]:
    """Counts per module, status and risk tier (for charts); ``rows_missing_required`` = rows
    the module scored without every required input (their estimates are less certain)."""
    code = MODULE_CODES[module]
    names = {"A": "early_detection", "B": "complications", "C": "readmission"}
    missing = missing_required or {}
    codes = [code] if code != "combined" else list(COMBINED_PREFIX)
    mods = {
        names[m]: {
            **_module_summary(m, res, "" if code != "combined" else COMBINED_PREFIX[m]),
            "rows_missing_required": int(missing.get(m, 0)),
        }
        for m in codes
    }
    return {"rows": len(res), "modules": mods}


def errors_summary(errors: list[dict[str, Any]], limit: int = 20) -> dict[str, Any]:
    by_module = Counter(str(e.get("module", "")) for e in errors)
    return {
        "invalid_rows": len({(e.get("module"), e["row"]) for e in errors}),
        "by_module": {k: v for k, v in by_module.items() if k},
        "first": [{k: e[k] for k in ("row", "errors", "module") if k in e} for e in errors[:limit]],
        "truncated": len(errors) > limit,
    }


__all__ = [
    "EXPLAIN_MODES",
    "MODULE_CODES",
    "ChunkResult",
    "combined_flats",
    "errors_summary",
    "run_chunk",
    "run_module",
    "status_counts",
    "summary",
]
