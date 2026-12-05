"""Artifact size, load time and prediction latency of the Module C model.

Timings depend on the machine: the CPU count, Python and library versions are stored with them.
Latency is measured through :class:`ModuleCPredictor` (schema validation + preprocessing +
model) on VALIDATION rows written as friendly inputs, and for the bare model on stored features.
Compression is applied only if the artifact exceeds ``compress_above_mb``; the compressed size and
load time are always measured on a temporary copy so the trade-off is visible either way.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
import sklearn

from modules.hospital_outcome.prediction.predictor import ModuleCPredictor
from modules.hospital_outcome.training.features import AGE_BANDS
from shared.utilities.download import sha256_file

MARK_START = "<!-- artifact-performance:start -->"
MARK_END = "<!-- artifact-performance:end -->"
COUNTS = [
    "time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications",
    "number_outpatient", "number_emergency", "number_inpatient", "number_diagnoses",
    "n_meds_used", "n_meds_changed", "n_meds_up", "n_meds_down",
]  # fmt: skip


def friendly_records(frame: pd.DataFrame) -> pd.DataFrame:
    """Processed encounter rows -> predictor inputs (as a user would fill them in)."""

    def cat(v: Any) -> Any:
        return None if pd.isna(v) or v == "Missing" else str(v)

    out = pd.DataFrame(
        {
            "patient_id": frame["encounter_id"].astype(str),
            "age_band": [AGE_BANDS[int(a)] for a in frame["age_ordinal"]],
            "gender": frame["gender"].map(cat),
            "race": frame["race"].map(cat),
            "payer_code": frame["payer_code"].map(cat),
            "medical_specialty": frame["medical_specialty"].map(cat),
            "medication_changed": frame["change"].eq("Ch"),
            "on_diabetes_medication": frame["diabetesMed"].eq("Yes"),
        }
    )
    for c in ("admission_type", "discharge_disposition", "admission_source", "max_glu_serum",
              "A1Cresult", "insulin", "metformin"):  # fmt: skip
        out[c] = frame[c].astype(str).to_numpy()
    for c in COUNTS:
        out[c] = frame[c].astype(int).to_numpy()
    for k in (1, 2, 3):
        out[f"diag_{k}_group"] = frame[f"diag_{k}_group"].map(cat).to_numpy()
    return out.astype(object).where(out.notna(), None)


def _median_seconds(fn: Callable[[], Any], repeats: int, warmup: int = 1) -> float:
    for _ in range(warmup):
        fn()
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def measure(
    predictor: ModuleCPredictor,
    model_path: Path,
    val: pd.DataFrame,
    n_batch: int = 10_000,
    repeats: dict[str, int] | None = None,
    compress_level: int = 3,
) -> dict[str, Any]:
    reps = {"load": 5, "one": 50, "batch": 3, **(repeats or {})}
    rows = val.head(n_batch)
    if len(rows) < n_batch:
        raise ValueError(f"need {n_batch} validation rows, have {len(rows)}")
    friendly = friendly_records(rows)
    one = {k: v for k, v in friendly.iloc[0].to_dict().items() if v is not None}
    features = rows[predictor.m.features]

    size = model_path.stat().st_size
    load_s = _median_seconds(lambda: joblib.load(model_path), reps["load"], warmup=0)
    with tempfile.TemporaryDirectory() as tmp:
        cpath = Path(tmp) / "model_compressed.joblib"
        t0 = time.perf_counter()
        joblib.dump(predictor.m.model, cpath, compress=compress_level)
        dump_s = time.perf_counter() - t0
        csize = cpath.stat().st_size
        cload_s = _median_seconds(lambda: joblib.load(cpath), reps["load"], warmup=0)

    return {
        "model_file": model_path.name,
        "model_sha256": sha256_file(model_path),
        "size_bytes": size,
        "size_mb": round(size / 1e6, 2),
        "load_seconds_median": round(load_s, 4),
        "predict_one_seconds_median": round(
            _median_seconds(lambda: predictor.predict_one(one), reps["one"]), 5
        ),
        f"predict_batch_{n_batch}_seconds_median": round(
            _median_seconds(lambda: predictor.predict_batch(friendly), reps["batch"]), 3
        ),
        f"model_only_{n_batch}_seconds_median": round(
            _median_seconds(lambda: predictor.m.model.predict_proba(features), reps["batch"]),
            3,
        ),
        "batch_rows": n_batch,
        "repeats": reps,
        "compression_check": {
            "joblib_compress_level": compress_level,
            "size_mb": round(csize / 1e6, 2),
            "load_seconds_median": round(cload_s, 4),
            "dump_seconds": round(dump_s, 3),
        },
        "environment": {
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "platform": platform.system(),
            "scikit_learn": sklearn.__version__,
        },
    }


def apply_compression(
    predictor: ModuleCPredictor, model_path: Path, meta_path: Path, level: int
) -> None:
    """Rewrite the artifact compressed and update its hash in metadata."""
    joblib.dump(predictor.m.model, model_path, compress=level)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["model_sha256"] = sha256_file(model_path)
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def report_section(perf: dict[str, Any]) -> str:
    n = perf["batch_rows"]
    c = perf["compression_check"]
    env = perf["environment"]
    decision = (
        f"compressed with joblib level {c['joblib_compress_level']} "
        f"(over the {perf['compress_above_mb']:g} MB limit)"
        if perf["compressed"]
        else f"not compressed (under the {perf['compress_above_mb']:g} MB limit)"
    )
    lines = [
        MARK_START,
        "## Artifact size and latency",
        "",
        f"Measured by `scripts/benchmark_module_c.py` on {env['cpu_count']} CPUs "
        f"({env['platform']}, Python {env['python']}, scikit-learn {env['scikit_learn']}); "
        "timings depend on the machine. Medians of repeated runs; predictor timings include "
        f"schema validation and preprocessing. Batch rows: the first {n:,} VALIDATION "
        "encounters as friendly inputs.",
        "",
        "| Measure | Value |",
        "|---|---:|",
        f"| `model.joblib` size | {perf['size_mb']:.1f} MB |",
        f"| Load time | {perf['load_seconds_median']:.3f} s |",
        f"| Predict 1 row (predictor) | {perf['predict_one_seconds_median'] * 1000:.1f} ms |",
        f"| Predict {n:,} rows (predictor batch) | "
        f"{perf[f'predict_batch_{n}_seconds_median']:.2f} s |",
        f"| Predict {n:,} rows (model only) | {perf[f'model_only_{n}_seconds_median']:.2f} s |",
        "",
        f"Artifact {decision}. For comparison, joblib compression level "
        f"{c['joblib_compress_level']} would give {c['size_mb']:.1f} MB with a load time of "
        f"{c['load_seconds_median']:.3f} s.",
        MARK_END,
    ]
    return "\n".join(lines)


def update_report(report_path: Path, section: str, before: str = "## Concerns") -> None:
    text = report_path.read_text(encoding="utf-8")
    if MARK_START in text:
        a = text.index(MARK_START)
        b = text.index(MARK_END) + len(MARK_END)
        text = text[:a] + section + text[b:]
    else:
        i = text.index(before)
        text = text[:i] + section + "\n\n" + text[i:]
    report_path.write_text(text, encoding="utf-8")


def update_metadata(meta_path: Path, perf: dict[str, Any]) -> None:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta["model_sha256"] != perf["model_sha256"]:
        raise ValueError("benchmark was run on a different model file than metadata.json")
    meta["artifact_performance"] = perf
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")


__all__ = [
    "apply_compression",
    "friendly_records",
    "measure",
    "report_section",
    "update_metadata",
    "update_report",
]
