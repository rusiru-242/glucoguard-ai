"""Verify every expected dataset file and write datasets/<module>/MANIFEST.json.

Opens each file with the right reader (read_sas for XPT, fixed-width for LMF .dat, read_csv
for CSV), prints row/column counts read from the files and checks the validation rules in
configs/datasets.yaml. Exit code 1 if any REQUIRED file is missing or invalid.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from shared.data_acquisition.specs import load_datasets_config  # noqa: E402
from shared.data_acquisition.verify import (  # noqa: E402
    verify_all,
    verify_exit_code,
    verify_report,
)
from shared.utilities.logging_setup import setup_logging  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-write", action="store_true", help="do not update MANIFEST.json")
    args = parser.parse_args(argv)
    setup_logging()
    cfg = load_datasets_config(args.config)
    records = verify_all(cfg, get_project_root(), write_manifests=not args.no_write)
    print(verify_report(records, cfg))
    return verify_exit_code(records)


if __name__ == "__main__":
    sys.exit(main())
