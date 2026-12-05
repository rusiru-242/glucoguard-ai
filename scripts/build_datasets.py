"""Rebuild every processed dataset from the raw files.

Harmonises NHANES (2011-2023 and 1999-2004), builds Module A, Module B (kidney,
cardiovascular, cardiovascular survival, eye, neuropathy) and Module C datasets, writes
train/val/test parquet files, SPLITS.json manifests and reports in reports/data/.
Deterministic: same raw files + same configs -> identical outputs.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

import pandas as pd  # noqa: E402

from modules.complication_intelligence import common as module_b  # noqa: E402
from modules.complication_intelligence.cardiovascular import (  # noqa: E402
    preprocessing as cardiovascular,
)
from modules.complication_intelligence.eye import preprocessing as eye  # noqa: E402
from modules.complication_intelligence.kidney import preprocessing as kidney  # noqa: E402
from modules.complication_intelligence.neurological import (  # noqa: E402
    preprocessing as neuropathy,
)
from modules.early_detection.preprocessing import build as module_a  # noqa: E402
from modules.hospital_outcome.preprocessing import build as module_c  # noqa: E402
from shared.data_acquisition.report import format_table  # noqa: E402
from shared.data_acquisition.specs import load_datasets_config  # noqa: E402
from shared.data_processing.nhanes import (  # noqa: E402
    build_nhanes_table,
    load_harmonisation,
    load_lmf,
)
from shared.utilities.logging_setup import get_logger, setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402
from shared.utilities.seed import set_seed  # noqa: E402

MODULES = ("a", "b", "c")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modules", default="a,b,c", help="comma-separated subset of a,b,c")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)
    wanted = {m.strip().lower() for m in args.modules.split(",") if m.strip()}
    if not wanted <= set(MODULES):
        parser.error(f"--modules must be a subset of {MODULES}")

    setup_logging(args.log_level)
    log = get_logger("build_datasets")
    root = get_project_root()
    datasets_cfg = load_datasets_config()
    harm = load_harmonisation()
    summary: list[list[object]] = []
    warnings: list[str] = []

    nhanes = None
    if wanted & {"a", "b"}:
        cfg_a = module_a.load_module_config()
        log.info("=== NHANES harmonisation (2011-2023) ===")
        nhanes = build_nhanes_table(
            datasets_cfg, harm, cfg_a["data"]["nhanes_set"], cfg_a["data"]["cycles"], root
        )

    if "a" in wanted:
        log.info("=== Module A ===")
        cfg_a = module_a.load_module_config()
        set_seed(int(cfg_a["seed"]))
        pima_path = root / cfg_a["data"]["pima"]
        pima = pd.read_csv(pima_path) if pima_path.is_file() else None
        res_a = module_a.build(nhanes, cfg_a, root, pima=pima)
        summary += module_a.summarise(res_a)
        warnings += [f"[A] {w}" for w in res_a.warnings]

    if "b" in wanted:
        log.info("=== Module B ===")
        cfg_b = module_b.load_module_config()
        set_seed(int(cfg_b["seed"]))
        nb_cycles = cfg_b["complications"]["neuropathy"]["cycles"]
        old = build_nhanes_table(
            datasets_cfg, harm, cfg_b["complications"]["neuropathy"]["data"], nb_cycles, root
        )
        lmf = load_lmf(datasets_cfg, cfg_b["lmf"]["set"], root)
        results = [
            kidney.build(nhanes, cfg_b, root),
            cardiovascular.build(nhanes, cfg_b, root),
            cardiovascular.build_survival(nhanes, lmf, cfg_b, root),
            eye.build(nhanes, cfg_b, root),
            neuropathy.build(old, cfg_b, root),
        ]
        manifest_b = module_b.build_all(results, cfg_b, root)
        summary += module_b.summarise(manifest_b)
        warnings += [f"[B] {w}" for r in results for w in r.warnings]

    if "c" in wanted:
        log.info("=== Module C ===")
        cfg_c = module_c.load_module_config()
        set_seed(int(cfg_c["seed"]))
        raw = module_c.load_encounters(
            root / cfg_c["data"]["encounters"], cfg_c["data"]["missing_token"]
        )
        ids_text = (root / cfg_c["data"]["ids_mapping"]).read_text(encoding="utf-8")
        res_c = module_c.build(raw, ids_text, cfg_c, root)
        summary += module_c.summarise(res_c)
        warnings += [f"[C] {w}" for w in res_c.warnings]

    print("\nClass balance (labelled rows and positives per split)")
    print(
        format_table(
            ["dataset", "label", "split", "labelled", "positives", "prevalence"],
            [[str(c) if not isinstance(c, int) else f"{c:,}" for c in r] for r in summary],
        )
    )
    print("\nWarnings" + ("" if warnings else ": none"))
    for w in warnings:
        print(f"  - {w}")
    print("\nReports: reports/data/   Manifests: datasets/<module>/SPLITS.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
