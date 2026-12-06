"""Phase 08: global SHAP explanations for every selected model (TRAIN background, VALIDATION).

    python scripts/explain_models.py                 # all models, figures as HTML + PNG
    python scripts/explain_models.py --backgrounds   # (re)build the TRAIN backgrounds only
    python scripts/explain_models.py --models module_c.readmit_30d --no-png
    python scripts/explain_models.py --examples-only # patient examples + report only

Writes reports/xai/<model id>/ (figures, global_importance.json), reports/xai/survival_cox.json
and reports/xai/xai_report.md. Never reads a test split, never retrains a model.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import json  # noqa: E402

from shared.evaluation.dashboard import clean  # noqa: E402
from shared.explainability.background import build_background  # noqa: E402
from shared.explainability.display import FeatureDisplay  # noqa: E402
from shared.explainability.report import build_report  # noqa: E402
from shared.explainability.run import (  # noqa: E402
    explain_model,
    phase07_flags,
    refresh_examples,
    survival_coefficients,
)
from shared.utilities.config import load_config  # noqa: E402
from shared.utilities.logging_setup import get_logger  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402

log = get_logger("explain_models")


def main() -> int:
    # reads and writes under GLUCOGUARD_ROOT, like the training scripts
    root = get_project_root()
    out = root / "reports" / "xai"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backgrounds", action="store_true", help="rebuild backgrounds and stop")
    ap.add_argument("--rebuild-backgrounds", action="store_true")
    ap.add_argument("--models", nargs="*", help="model ids (default: all in configs/xai.yaml)")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument(
        "--examples-only",
        action="store_true",
        help="recompute only the patient examples in existing outputs, then the report",
    )
    args = ap.parse_args()

    cfg = load_config("xai.yaml")
    entries = [m for m in cfg["models"] if not args.models or m["id"] in args.models]
    if args.backgrounds:
        for m in entries:
            rows = build_background(
                root / m["dir"], root, cfg["background"]["max_rows"], cfg["seed"]
            )
            log.info("%s: background of %d TRAIN rows", m["id"], len(rows))
        return 0

    display = FeatureDisplay.load()
    flags = phase07_flags(root)
    for m in entries:
        if args.examples_only:
            refresh_examples(m, cfg, root, display, out)
            log.info("%s: examples refreshed", m["id"])
        else:
            explain_model(
                m, cfg, root, display, out, flags, not args.no_png, args.rebuild_backgrounds
            )
    (out / "survival_cox.json").write_text(
        json.dumps(clean(survival_coefficients(root, cfg, display)), indent=1) + "\n",
        encoding="utf-8",
    )
    results = [
        json.loads((out / m["id"] / "global_importance.json").read_text(encoding="utf-8"))
        for m in cfg["models"]
        if (out / m["id"] / "global_importance.json").exists()
    ]
    (out / "xai_report.md").write_text(build_report(results, out, display), encoding="utf-8")
    log.info("wrote %s", out / "xai_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
