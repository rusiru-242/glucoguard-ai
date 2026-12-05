"""Train, tune, calibrate and select Module A models from configs/module_a_training.yaml.

Uses the TRAIN and VALIDATION splits only (the 2021-2023 test split is never loaded).
Writes models/module_a/<label>/{model.joblib, metadata.json}, the validation report,
metrics JSON, CV results and figures in reports/module_a/.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from modules.early_detection.training.data import load_training_config  # noqa: E402
from modules.early_detection.training.figures import write_figures  # noqa: E402
from modules.early_detection.training.report import write_report  # noqa: E402
from modules.early_detection.training.train import train_all  # noqa: E402
from shared.data_acquisition.report import format_table  # noqa: E402
from shared.utilities.logging_setup import get_logger, setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--config", default=None, help="training config (default module_a_training.yaml)"
    )
    parser.add_argument("--labels", default=None, help="comma-separated subset of labels")
    parser.add_argument("--n-iter", type=int, default=None, help="override search budget")
    parser.add_argument("--no-png", action="store_true", help="write HTML figures only")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    log = get_logger("train_module_a")
    root = get_project_root()
    cfg = load_training_config(args.config)
    if args.n_iter is not None:
        cfg["search"]["n_iter"] = args.n_iter
    labels = [s.strip() for s in args.labels.split(",")] if args.labels else None
    if labels and not set(labels) <= set(cfg["labels"]):
        parser.error(f"--labels must be a subset of {list(cfg['labels'])}")
    set_seed(int(cfg["seed"]))

    results = train_all(cfg, root, labels)
    write_report(results, cfg, root)
    for r in results:
        write_figures(r, root / cfg["output"]["figures_dir"], png=not args.no_png)

    rows = []
    for r in results:
        m = r.primary_metric
        for name, c in r.candidates.items():
            rows.append(
                [
                    r.label,
                    ("* " if name == r.selected else "  ") + name,
                    f"{c.tuning.cv[m]['mean']:.4f} +/- {c.tuning.cv[m]['std']:.4f}",
                    f"{c.val['roc_auc']:.4f}",
                    f"{c.val['pr_auc']:.4f}",
                    f"{c.apparent[m]:.4f}",
                    f"{c.tuning.search_seconds:.0f}",
                ]
            )
    print("\nValidation comparison (uncalibrated candidates; * = selected)")
    print(
        format_table(
            [
                "label",
                "model",
                "CV primary (train)",
                "val ROC-AUC",
                "val PR-AUC",
                "in-sample",
                "tune s",
            ],
            rows,
        )
    )
    print("\nSelected models (calibrated, validation)")
    sel_rows = []
    for r in results:
        f = r.final
        t = f["at_threshold"]
        sel_rows.append(
            [
                r.label,
                r.selected,
                r.weighting["kept"],
                r.calibration["method"],
                f"{f['threshold']:.4f}",
                f"{f['val']['roc_auc']:.4f}",
                f"{f['val']['pr_auc']:.4f}",
                f"{r.calibration['val_brier_after']:.4f}",
                f"{t['recall']:.3f}",
                f"{t['specificity']:.3f}",
                f"{t['precision']:.3f}",
                f"{t['npv']:.3f}",
            ]
        )
    print(
        format_table(
            [
                "label",
                "model",
                "weights",
                "calibration",
                "threshold",
                "ROC-AUC",
                "PR-AUC",
                "Brier",
                "sens",
                "spec",
                "PPV",
                "NPV",
            ],
            sel_rows,
        )
    )
    print("\nConcerns")
    any_c = False
    for r in results:
        for concern in r.concerns:
            any_c = True
            print(f"  - [{r.label}] {concern}")
    if not any_c:
        print("  - none")
    log.info("report: %s", cfg["output"]["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
