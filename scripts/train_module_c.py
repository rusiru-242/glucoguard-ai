"""Train, select, calibrate and set operating points for the Module C 30-day readmission model.

Rules: configs/module_c_training.yaml (pre-registered). TRAIN and VALIDATION only (the
patient-grouped test split is never loaded). Writes models/module_c/readmit_30d/{model.joblib,
metadata.json} and the validation report, metrics JSON, CV results and figures in
reports/module_c/.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
from typing import Any  # noqa: E402

from modules.hospital_outcome.training.data import load_training_config  # noqa: E402
from modules.hospital_outcome.training.report import write_report  # noqa: E402
from modules.hospital_outcome.training.train import train_all  # noqa: E402
from shared.data_acquisition.report import format_table  # noqa: E402
from shared.utilities.logging_setup import get_logger, setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402


def _ci(d: dict[str, Any], nd: int = 3) -> str:
    return f"{d['estimate']:.{nd}f} ({d['low']:.{nd}f}-{d['high']:.{nd}f})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=None, help="default module_c_training.yaml")
    parser.add_argument("--n-iter", type=int, default=None, help="override search budget (testing)")
    parser.add_argument("--no-png", action="store_true", help="write HTML figures only")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    log = get_logger("train_module_c")
    root = get_project_root()
    cfg = load_training_config(args.config)
    if args.n_iter is not None:
        log.warning("search budget overridden (%d): not the pre-registered run", args.n_iter)
        cfg["search"]["n_iter"] = args.n_iter
    set_seed(int(cfg["seed"]))

    r = train_all(cfg, root)
    write_report(r, cfg, root, png=not args.no_png)

    rows = []
    for name, c in r.candidates.items():
        cv = c.tuning.cv["roc_auc"]
        rows.append(
            [
                ("* " if name == r.selected else "  ") + name,
                f"{cv['mean']:.4f} +/- {cv['std']:.4f} (SE {cv['se']:.4f})",
                f"{c.apparent['roc_auc']:.4f}",
                _ci(c.val_ci["roc_auc"]),
                _ci(c.val_ci["pr_auc"]),
                f"{c.val['brier']:.4f}",
                f"{c.tuning.search_seconds / 60:.1f}",
            ]
        )
    print("\nCandidates (uncalibrated; * = selected by the pre-registered rule)")
    print(
        format_table(
            [
                "model",
                "CV ROC-AUC (train)",
                "in-sample",
                "val ROC-AUC (95% CI)",
                "val PR-AUC (95% CI)",
                "val Brier",
                "tune min",
            ],
            rows,
        )
    )
    print(f"\n{r.selection_reason}\n{r.calibration['rule']}")
    print(
        f"Selected (calibrated): val ROC-AUC {_ci(r.final['val_ci']['roc_auc'])}, PR-AUC "
        f"{_ci(r.final['val_ci']['pr_auc'])}, Brier {r.final['val']['brier']:.4f}"
    )
    op_rows = []
    for k, o in r.operating_points.items():
        m = o["metrics"]
        op_rows.append(
            [
                k,
                f"{o['threshold']:.4f}",
                f"{m['positive_rate']:.3f}",
                f"{m['recall']:.3f}",
                f"{m['specificity']:.3f}",
                f"{m['precision']:.3f}",
                f"{m['npv']:.3f}",
                f"{m['f1']:.3f}",
                f"{m['lift']:.2f}",
            ]
        )
    print("\nOperating points (validation)")
    print(
        format_table(
            ["point", "threshold", "flagged", "sens", "spec", "PPV", "NPV", "F1", "lift"], op_rows
        )
    )
    for key, s in r.sensitivity.items():
        d = s["val_diff"]
        print(
            f"\nSensitivity {key}: val ROC-AUC full - variant {_ci(d['roc_auc'], 4)}; "
            f"PR-AUC {_ci(d['pr_auc'], 4)}"
        )
    print("\nConcerns")
    for concern in r.concerns or ["none"]:
        print(f"  - {concern}")
    print(f"\nRun time {r.run_time['total'] / 60:.1f} min")
    log.info("report: %s", cfg["output"]["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
