"""Train the pre-registered Module B no-BP variants (configs/evaluation_plan.yaml, module_b).

``kidney_reduced_no_bp`` and ``cardiovascular_no_bp`` (configs/module_b.yaml) use the same
pre-registered candidates, tuning, selection, calibration and threshold rules as the other
classifiers, on TRAIN and VALIDATION only. Saves models/module_b/<name>/ and their CV results;
the Module B validation report is not rewritten. Run before the Phase 07 test evaluation.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from modules.complication_intelligence.training.data import (  # noqa: E402
    dataset_name,
    load_manifest,
    load_module_config,  # noqa: E402
)
from modules.complication_intelligence.training.train import (  # noqa: E402
    load_frames,
    save_artifacts,
    train_classifier,
)
from shared.utilities.logging_setup import setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402

VARIANTS = ("kidney_reduced_no_bp", "cardiovascular_no_bp")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)
    setup_logging(args.log_level)
    cfg = load_module_config()
    set_seed(int(cfg["modelling"]["seed"]))
    # data and outputs follow GLUCOGUARD_ROOT like the other training scripts (a scratch copy in
    # scripts/verify_reproducibility.py must never write into this checkout)
    root = get_project_root()
    manifest = load_manifest(cfg, root)
    out = cfg["modelling"]["output"]
    for name in VARIANTS:
        train_df, val_df = load_frames(dataset_name(cfg, name), cfg, root, manifest)
        res = train_classifier(name, cfg, train_df, val_df, manifest)
        save_artifacts(name, res.model, res.metadata, root / out["models_dir"], root)
        for cand, c in res.candidates.items():
            c.tuning.cv_results.to_csv(
                root / out["cv_results_dir"] / f"{name}_{cand}.csv",
                index=False,
                float_format="%.6g",
            )
        ci = res.final["val_ci"]["roc_auc"]
        print(
            f"{name}: selected {res.selected}; validation ROC-AUC {ci['estimate']:.3f} "
            f"({ci['low']:.3f}-{ci['high']:.3f}); threshold {res.final['threshold']:.4f}"
        )
        print(f"  {res.selection_reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
