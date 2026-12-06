"""Add the presentation risk tiers to the saved Module C model's metadata and report.

The tiers (configs/module_c_risk_tiers.yaml) reuse the two stored thresholds; the model is not
retrained or changed. VALIDATION only. Training writes the same section itself, so this is
needed only for a model trained before the tiers existed.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402

import joblib  # noqa: E402
import numpy as np  # noqa: E402

from modules.hospital_outcome.prediction.predictor import LABEL  # noqa: E402
from modules.hospital_outcome.training.data import (  # noqa: E402
    load_data_config,
    load_split,
    load_training_config,
)
from modules.hospital_outcome.training.tiers import (  # noqa: E402
    MARK_START,
    load_tier_config,
    tier_metadata,
    tier_report_section,
    update_report,
)
from shared.utilities.download import sha256_file  # noqa: E402
from shared.utilities.logging_setup import setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402

OLD_SENTENCE = "Risk category: "


def main() -> int:
    # reads and writes under GLUCOGUARD_ROOT, like the training scripts
    root = get_project_root()
    setup_logging(None)
    cfg = load_training_config()
    mdir = root / cfg["output"]["models_dir"] / LABEL
    meta_path = mdir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if sha256_file(mdir / "model.joblib") != meta["model_sha256"]:
        raise SystemExit("model.joblib does not match metadata.json")
    model = joblib.load(mdir / "model.joblib")
    val = load_split("val", load_data_config(cfg), root)
    feats = meta["features"]["numeric"] + meta["features"]["categorical"]
    p = model.predict_proba(val[feats])[:, 1]
    y = val[cfg["label"]].astype(int).to_numpy()
    ops = meta["operating_points"]
    cap = ops["capacity"]
    if not np.isclose(np.mean(p >= cap["threshold"]), cap["validation"]["flagged_share"]):
        raise SystemExit("validation probabilities do not reproduce the stored capacity share")

    tiers = tier_metadata(load_tier_config(), y, p, ops)
    meta["risk_tiers"] = tiers
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    report = root / cfg["output"]["report"]
    section = tier_report_section(tiers)
    text = report.read_text(encoding="utf-8")
    if MARK_START not in text:  # replace the old two-category sentence
        i = text.index(OLD_SENTENCE)
        j = text.index("\n", i)
        report.write_text(text[:i] + section + text[j:], encoding="utf-8")
    else:
        update_report(report, section, after=OLD_SENTENCE)

    print(f"{'tier':<14} {'n':>7} {'share':>6} {'readmitted':>10} {'rate':>6} {'PPV>=':>6}")
    for t in tiers["validation"]:
        print(
            f"{t['name']:<14} {t['n']:>7,} {t['share']:>6.3f} {t['positives']:>10,} "
            f"{t['observed_rate']:>6.3f} {t['ppv_at_or_above']:>6.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
