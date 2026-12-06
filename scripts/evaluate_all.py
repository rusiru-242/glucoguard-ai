"""Phase 07: evaluate every saved model ONCE on its held-out test set.

Plan: configs/evaluation_plan.yaml.

The first run writes reports/evaluation/TEST_RUN.json BEFORE any test split is read; a second
run is refused unless --rerun-reason "<text>" is given (logged in TEST_RUN.json and CLAUDE.md).
Selected models are loaded from disk and never retrained; validation thresholds are applied
unchanged. Outputs: final_evaluation_report.md, model_cards/, dashboard/*.json, figures/ and
test_results.json under reports/evaluation/.

--dry-run-on-validation DIR runs the same pipeline with each VALIDATION split standing in for
test (no test file is read, no lock is written) and writes to DIR, which must be outside
reports/. Use it to check the pipeline end to end before the real run.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from typing import Any  # noqa: E402

from shared.evaluation.dashboard import clean, iter_models, write_dashboard  # noqa: E402
from shared.evaluation.dry_run import ValidationStandInSession  # noqa: E402
from shared.evaluation.evaluate import load_plan  # noqa: E402
from shared.evaluation.figures import model_figures  # noqa: E402
from shared.evaluation.lock import log_rerun_decision, open_session  # noqa: E402
from shared.evaluation.model_cards import write_model_cards  # noqa: E402
from shared.evaluation.report import build_report  # noqa: E402
from shared.utilities.logging_setup import get_logger, setup_logging  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402

PLAN = ROOT / "configs" / "evaluation_plan.yaml"


def run_modules(plan: dict[str, Any], session: Any, modules: list[str]) -> dict[str, Any]:
    from modules.complication_intelligence.evaluation.evaluate import evaluate_module_b
    from modules.early_detection.evaluation.evaluate import evaluate_module_a
    from modules.hospital_outcome.evaluation.evaluate import evaluate_module_c

    fns = {"A": evaluate_module_a, "B": evaluate_module_b, "C": evaluate_module_c}
    log = get_logger("evaluate_all")
    out: dict[str, Any] = {}
    for key in modules:
        t0 = time.perf_counter()
        log.info("evaluating module %s", key)
        out[key] = fns[key](plan, ROOT, session)
        log.info("module %s done in %.0f s", key, time.perf_counter() - t0)
    return out


def write_outputs(
    results: dict[str, Any], out_dir: Path, png: bool, root: Path = ROOT
) -> dict[str, list[str]]:
    fig_dir = out_dir / "figures"
    figures = {m["id"]: model_figures(m, fig_dir, png) for m in iter_models(results)}
    write_dashboard(results, out_dir / "dashboard")
    selected = [m for key in ("A", "B", "C") if key in results
                for m in results[key]["models"].values()]  # fmt: skip
    write_model_cards(selected, figures, out_dir / "model_cards")
    (out_dir / "final_evaluation_report.md").write_text(
        build_report(results, figures, root=root), encoding="utf-8"
    )
    (out_dir / "test_results.json").write_text(
        json.dumps(clean(results), indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return figures


def summary(results: dict[str, Any]) -> dict[str, Any]:
    return {
        m["id"]: {
            "test_roc_auc": m["test"]["discrimination"]["roc_auc"]["estimate"],
            "roc_auc_drop_flagged": m["val_vs_test"]["roc_auc_drop_flagged"],
            "calibration_flags": len(m["test"]["calibration_flags"]),
            "flagged_subgroups": len(m["flagged_subgroups"]),
        }
        for m in iter_models(results)
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rerun-reason", default=None, help="required for any run after the first")
    parser.add_argument("--dry-run-on-validation", type=Path, default=None, metavar="DIR")
    parser.add_argument("--modules", default="A,B,C", help="dry run only: subset, e.g. C")
    parser.add_argument("--bootstrap-n", type=int, default=None, help="dry run only")
    parser.add_argument("--no-png", action="store_true")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)
    setup_logging(args.log_level)
    log = get_logger("evaluate_all")
    plan = load_plan(PLAN)
    set_seed(int(plan["seed"]))
    modules = [m.strip().upper() for m in args.modules.split(",")]
    dry = args.dry_run_on_validation
    if not dry and (modules != ["A", "B", "C"] or args.bootstrap_n is not None):
        parser.error("--modules and --bootstrap-n are for --dry-run-on-validation only")

    if dry:
        out_dir = dry.resolve()
        if (ROOT / "reports").resolve() in [out_dir, *out_dir.parents]:
            parser.error("the dry-run output directory must be outside reports/")
        if args.bootstrap_n is not None:
            plan["bootstrap"]["n"] = args.bootstrap_n
        session: Any = ValidationStandInSession(ROOT)
        log.warning("DRY RUN: validation splits stand in for test; outputs are NOT test results")
    else:
        out_dir = ROOT / "reports" / "evaluation"
        session = open_session(out_dir / "TEST_RUN.json", PLAN, ROOT, args.rerun_reason)
        if args.rerun_reason:
            log_rerun_decision(ROOT / "CLAUDE.md", args.rerun_reason, session.run["run"])
    try:
        results = run_modules(plan, session, modules)
        results["run"] = {**session.run, "plan": session.record["plan"]}
        results["run"].pop("summary", None)
        figures = write_outputs(results, out_dir, png=not args.no_png)
    except BaseException as exc:
        session.fail(f"{type(exc).__name__}: {exc}")
        raise
    session.complete(summary(results))
    if not dry:  # final status in the committed results
        results["run"] = {**session.run, "plan": session.record["plan"]}
        (out_dir / "test_results.json").write_text(
            json.dumps(clean(results), indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        # rebuild the report and dashboard so they show the final run status
        (out_dir / "final_evaluation_report.md").write_text(
            build_report(results, figures, root=ROOT), encoding="utf-8"
        )
        write_dashboard(results, out_dir / "dashboard")
    for mid, s in summary(results).items():
        print(f"{mid:45s} test ROC-AUC {s['test_roc_auc']:.3f}  drop flagged "
              f"{s['roc_auc_drop_flagged']}  calib flags {s['calibration_flags']}  "
              f"subgroup flags {s['flagged_subgroups']}")  # fmt: skip
    print(f"outputs: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
