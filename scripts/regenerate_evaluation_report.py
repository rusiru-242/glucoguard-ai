"""Rebuild final_evaluation_report.md and dashboard/*.json from the saved test_results.json.

Opens no test split and runs no model: the report is regenerated from the numbers the one
evaluation run wrote. TEST_RUN.json is read only, and the script checks that its bytes are
unchanged afterwards.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from typing import Any  # noqa: E402

from shared.evaluation.dashboard import iter_models, write_dashboard  # noqa: E402
from shared.evaluation.errors import CELLS  # noqa: E402
from shared.evaluation.evaluate import load_plan  # noqa: E402
from shared.evaluation.report import build_report  # noqa: E402
from shared.utilities.download import sha256_file  # noqa: E402

OUT = ROOT / "reports" / "evaluation"


KINDS = ("roc_pr", "calibration", "decision_curve", "subgroups")  # figures.model_figures order


def figures_on_disk(results: dict[str, Any], fig_dir: Path) -> dict[str, list[str]]:
    """Per model, the figure files written by the run, in the order the run listed them."""
    out = {}
    for m in iter_models(results):
        stem = m["id"].replace(".", "__")
        names = [f"{stem}_{k}.{ext}" for k in KINDS for ext in ("html", "png")]
        out[m["id"]] = [n for n in names if (fig_dir / n).exists()]
    return out


def _ordered(d: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    """``d`` with ``keys`` first (in that order), then any others as stored."""
    return {**{k: d[k] for k in keys if k in d}, **{k: v for k, v in d.items() if k not in keys}}


def restore_order(results: dict[str, Any]) -> dict[str, Any]:
    """test_results.json is written with sorted keys; put models, metrics, operating points,
    candidates and FP/FN columns back in plan / config / metadata order. Values untouched."""
    plan = load_plan()
    order = {
        "A": [i["label"] for i in plan["module_a"]["primary"]],
        "B": [i["classifier"] for i in plan["module_b"]["primary"]],
        "C": [i["label"] for i in plan["module_c"]["primary"]],
    }
    bp = plan["module_b"]["extras"]["bp_method_shift"]
    nobp = bp["no_bp_variants"]["classifiers"]
    shift = results["B"]["extras"]["bp_method_shift"]
    shift["datasets"] = _ordered(shift["datasets"], bp["datasets"])
    for d in shift["datasets"].values():
        d["variables"] = _ordered(d["variables"], bp["distributions"])
    for key in ("A", "B", "C"):
        mod = results[key]
        mod["models"] = _ordered(mod["models"], order[key])
        if "no_bp_variants" in mod:
            mod["no_bp_variants"] = _ordered(mod["no_bp_variants"], nobp)
        for m in [*mod["models"].values(), *mod.get("no_bp_variants", {}).values()]:
            vt = m["val_vs_test"]
            vt["metrics"] = _ordered(vt["metrics"], plan["val_vs_test"]["metrics"])
            t = m["test"]
            t["operating_points"] = _ordered(t["operating_points"], ["primary", "capacity"])
            m["thresholds"] = _ordered(m["thresholds"], ["primary", "capacity"])
            meta_dir = ROOT / "models" / f"module_{key.lower()}" / m["name"]
            meta = json.loads((meta_dir / "metadata.json").read_text(encoding="utf-8"))
            cells = _ordered(m["errors"]["cells"], list(CELLS))
            for c in cells.values():
                c["numeric_mean"] = _ordered(c["numeric_mean"], meta["features"]["numeric"])
            m["errors"]["cells"] = cells
    return results


def main() -> int:
    lock = OUT / "TEST_RUN.json"
    before = sha256_file(lock)
    results = restore_order(json.loads((OUT / "test_results.json").read_text(encoding="utf-8")))
    report = build_report(results, figures_on_disk(results, OUT / "figures"), root=ROOT)
    (OUT / "final_evaluation_report.md").write_text(report, encoding="utf-8")
    runs = json.loads(lock.read_text(encoding="utf-8"))["runs"]
    # the dashboard JSON is derived from the same results (its run record included); the run
    # record keeps the lock's key order, since test_results.json is saved with sorted keys
    results["run"] = _ordered(results["run"], list(runs[-1]))
    changed = update_dashboard(results, OUT / "dashboard")
    if sha256_file(lock) != before:
        raise RuntimeError("TEST_RUN.json changed while regenerating the report")
    print(
        f"report regenerated; dashboard files changed: {changed or 'none'}; "
        f"TEST_RUN.json unchanged ({len(runs)} run)"
    )
    return 0


def update_dashboard(results: dict[str, Any], out_dir: Path) -> list[str]:
    """Rewrite only the dashboard files whose content (parsed JSON) differs.

    Files that differ only in key order are left as they are, so a regeneration changes
    nothing but real differences.
    """
    with tempfile.TemporaryDirectory() as tmp:
        changed = []
        for name in write_dashboard(results, Path(tmp)):
            new, old = Path(tmp) / name, out_dir / name
            current = json.loads(old.read_text(encoding="utf-8")) if old.exists() else None
            if current != json.loads(new.read_text(encoding="utf-8")):
                shutil.copyfile(new, old)
                changed.append(name)
    return changed


if __name__ == "__main__":
    raise SystemExit(main())
