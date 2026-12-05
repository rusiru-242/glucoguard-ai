"""Train, select, calibrate and threshold the Module B complication models (configs/module_b.yaml).

Uses TRAIN and VALIDATION only (the 2017-2018 cycle and the neuropathy test split are never
loaded). Writes models/module_b/<name>/{model.joblib, metadata.json}, plus the validation report,
metrics JSON, CV results and figures in reports/module_b/. The cardiovascular-mortality Cox
model is EXPLORATORY.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from modules.complication_intelligence.cardiovascular.survival.train import (  # noqa: E402
    train_survival,
)
from modules.complication_intelligence.training.data import load_module_config  # noqa: E402
from modules.complication_intelligence.training.report import write_report  # noqa: E402
from modules.complication_intelligence.training.train import train_classifiers  # noqa: E402
from shared.data_acquisition.report import format_table  # noqa: E402
from shared.utilities.logging_setup import get_logger, setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402


def _ci(d: dict) -> str:
    return f"{d['estimate']:.3f} ({d['low']:.3f}-{d['high']:.3f})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=None, help="config (default module_b.yaml)")
    parser.add_argument("--complications", default=None, help="comma-separated subset")
    parser.add_argument("--no-survival", action="store_true", help="skip the exploratory Cox model")
    parser.add_argument("--n-iter", type=int, default=None, help="override search budget (testing)")
    parser.add_argument("--no-png", action="store_true", help="write HTML figures only")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    log = get_logger("train_module_b")
    root = get_project_root()
    cfg = load_module_config(args.config)
    if args.n_iter is not None:
        log.warning("search budget overridden (%d): not the pre-registered run", args.n_iter)
        cfg["modelling"]["search"]["n_iter"] = args.n_iter
    names = [s.strip() for s in args.complications.split(",")] if args.complications else None
    if names and not set(names) <= set(cfg["modelling"]["classifiers"]):
        parser.error(f"--complications must be a subset of {list(cfg['modelling']['classifiers'])}")
    set_seed(int(cfg["modelling"]["seed"]))

    results = train_classifiers(cfg, root, names)
    survival = None if args.no_survival else train_survival(cfg, root)
    write_report(results, survival, cfg, root, png=not args.no_png)

    rows = []
    for r in results:
        for name, c in r.candidates.items():
            cv = c.tuning.cv["roc_auc"]
            rows.append(
                [
                    r.name,
                    ("* " if name == r.selected else "  ") + name,
                    f"{cv['mean']:.4f} +/- {cv['std']:.4f}",
                    f"{c.apparent['roc_auc']:.4f}",
                    _ci(c.val_ci["roc_auc"]),
                    _ci(c.val_ci["pr_auc"]),
                ]
            )
    print("\nCandidates (uncalibrated; * = selected by the pre-registered rule)")
    print(
        format_table(
            [
                "complication",
                "model",
                "CV ROC-AUC (train)",
                "in-sample",
                "val ROC-AUC (95% CI)",
                "val PR-AUC (95% CI)",
            ],
            rows,
        )
    )

    sel = []
    for r in results:
        t = r.final["at_threshold"]
        sel.append(
            [
                r.name,
                r.selected,
                r.calibration["method"],
                f"{r.final['threshold']:.4f}",
                _ci(r.final["val_ci"]["roc_auc"]),
                f"{r.calibration['val_brier_after']:.4f}",
                f"{t['recall']:.3f}",
                f"{t['specificity']:.3f}",
                f"{t['precision']:.3f}",
                f"{t['npv']:.3f}",
                f"{r.n['val_pos']}",
            ]
        )
    print("\nSelected models (calibrated, validation)")
    print(
        format_table(
            [
                "complication",
                "model",
                "calibration",
                "threshold",
                "ROC-AUC (95% CI)",
                "Brier",
                "sens",
                "spec",
                "PPV",
                "NPV",
                "val pos",
            ],
            sel,
        )
    )

    for r in results:
        for key, s in r.sensitivity.items():
            d = s["val_diff"]
            print(
                f"\nSensitivity [{r.name}] {key}: val ROC-AUC full - reduced {_ci(d['roc_auc'])}; "
                f"PR-AUC {_ci(d['pr_auc'])}; CV ROC-AUC diff {s['cv_diff_mean']:.4f}"
            )

    if survival is not None:
        print(
            f"\nEXPLORATORY CV-mortality Cox: events train {survival.events['train']}, "
            f"val {survival.events['val']}; penalizer {survival.penalizer}; "
            f"val C-index {_ci(survival.c_index_val)}"
        )

    print("\nConcerns")
    items = [(r.name, txt) for r in results for txt in r.concerns]
    if survival is not None:
        items += [(survival.name, txt) for txt in survival.concerns]
    for name, txt in items:
        print(f"  - [{name}] {txt}")
    if not items:
        print("  - none")
    log.info("report: %s", cfg["modelling"]["output"]["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
