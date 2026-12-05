"""Machine-readable test metrics for the Phase 10 model-comparison dashboard.

Writes ``reports/evaluation/dashboard/index.json`` and one ``<model id>.json`` per evaluated
model. The schema is documented in documentation/evaluation_dashboard_schema.md and versioned by
``SCHEMA_VERSION``; values are copied from the results dict, never recomputed here.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
DISCLAIMER = "Research prototype - not for clinical diagnosis."


def clean(obj: Any) -> Any:
    """JSON-safe copy: NaN / inf -> None, numpy scalars -> Python."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, str):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _ci(d: dict[str, Any]) -> dict[str, Any]:
    return {"estimate": d["estimate"], "low": d["low"], "high": d["high"]}


def model_payload(m: dict[str, Any], plan_sha: str | None) -> dict[str, Any]:
    t = m["test"]
    ops = t["operating_points"]
    return {
        "schema_version": SCHEMA_VERSION,
        "disclaimer": DISCLAIMER,
        "split": "test",
        "plan_sha256": plan_sha,
        "id": m["id"],
        "module": m["module"],
        "name": m["name"],
        "label": m["label"],
        "role": m.get("role"),
        "selected_model": m["selected_model"],
        "calibration_method": m["calibration_method"],
        "version": m["version"],
        "thresholds": m["thresholds"],
        "summary": {
            "n": t["n"],
            "positives": t["positives"],
            "prevalence": t["prevalence"],
            "patients": t.get("groups"),
            "roc_auc": _ci(t["discrimination"]["roc_auc"]),
            "pr_auc": _ci(t["discrimination"]["pr_auc"]),
            "brier": t["brier"],
        },
        "calibration": {
            k: t["calibration"][k]
            for k in (
                "observed",
                "expected",
                "in_the_large",
                "observed_expected_ratio",
                "intercept",
                "slope",
                "max_bin_error",
            )
        }
        | {"flags": t["calibration_flags"]},
        "operating_points": {
            k: {kk: v for kk, v in op.items() if kk not in ("confusion_matrix", "ci")}
            | {"ci": {kk: _ci(vv) for kk, vv in op["ci"].items()}}
            for k, op in ops.items()
        },
        "confusion_matrices": {k: op["confusion_matrix"] for k, op in ops.items()},
        "curves": {
            "roc": t["curves"]["roc"],
            "pr": t["curves"]["pr"],
            "calibration": t["calibration"]["curve"],
            "decision_curve": t["decision_curve"],
        },
        "val_vs_test": m["val_vs_test"],
        "subgroups": m["subgroups"],
        "flagged_subgroups": m["flagged_subgroups"],
        "candidates": [
            {
                "model": name,
                "selected": c["selected"],
                "cv_mean_primary_train": c["cv_mean_primary_train"],
                "validation_roc_auc": c["validation"]["recomputed"],
                "validation_reproduced": c["validation"]["reproduced"],
                "test_roc_auc": _ci(c["test"]["roc_auc"]),
                "test_pr_auc": _ci(c["test"]["pr_auc"]),
                "test_brier": c["test"]["brier"],
            }
            for name, c in (m.get("secondary") or {}).get("candidates", {}).items()
        ],
        "tiers": m.get("tiers"),
    }


def iter_models(results: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for key in ("A", "B", "C"):
        mod = results.get(key)
        if not mod:
            continue
        out += list(mod["models"].values())
        out += list(mod.get("no_bp_variants", {}).values())
    return out


def write_dashboard(results: dict[str, Any], out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_sha = results["run"].get("plan_sha256")
    files = []
    index = []
    for m in iter_models(results):
        payload = clean(model_payload(m, plan_sha))
        name = f"{m['id']}.json"
        (out_dir / name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        files.append(name)
        index.append(
            {
                "id": m["id"],
                "file": name,
                "module": m["module"],
                "role": m.get("role"),
                "label": m["label"],
                "selected_model": m["selected_model"],
                "test_roc_auc": payload["summary"]["roc_auc"],
                "test_pr_auc": payload["summary"]["pr_auc"],
                "roc_auc_drop_flagged": m["val_vs_test"]["roc_auc_drop_flagged"],
                "calibration_flags": m["test"]["calibration_flags"],
                "flagged_subgroups": m["flagged_subgroups"],
            }
        )
    extras = {
        "survival_exploratory": results.get("B", {}).get("extras", {}).get("survival_exploratory"),
        "pima_check": results.get("A", {}).get("extras", {}).get("pima_check"),
    }
    (out_dir / "index.json").write_text(
        json.dumps(
            clean(
                {
                    "schema_version": SCHEMA_VERSION,
                    "disclaimer": DISCLAIMER,
                    "run": results["run"],
                    "models": index,
                    "extras": extras,
                }
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return ["index.json", *files]


__all__ = ["SCHEMA_VERSION", "clean", "iter_models", "model_payload", "write_dashboard"]
