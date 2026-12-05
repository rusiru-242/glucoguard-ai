"""Module C batch 30-day readmission estimates: CSV/Excel in -> results CSV out.

Input columns use the friendly names of modules/hospital_outcome/prediction/schema.py (e.g.
age_band, admission_type, discharge_disposition, time_in_hospital, number_inpatient,
num_medications, diag_1 / diag_1_icd10 / diag_1_group). Unknown columns are ignored and listed.
Every row gets a status (ok / not_applicable / insufficient_data / invalid); a bad row never
stops the batch. Research prototype - not a clinical decision tool.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import json  # noqa: E402

from modules.hospital_outcome.prediction.predictor import DISCLAIMER, ModuleCPredictor  # noqa: E402
from shared.utilities.logging_setup import setup_logging  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="input .csv or .xlsx file")
    parser.add_argument(
        "-o", "--output", default=None, help="results CSV (default <input>_results.csv)"
    )
    parser.add_argument("--models-dir", default=None, help="default models/module_c")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    src = Path(args.input)
    out = Path(args.output) if args.output else src.with_name(f"{src.stem}_results.csv")
    batch = ModuleCPredictor(models_dir=args.models_dir).predict_batch(src)
    batch.results.to_csv(out, index=False)

    print(f"Wrote {len(batch.results):,} rows to {out}")
    print(json.dumps(batch.summary, indent=2))
    if batch.errors:
        print(f"{len(batch.errors)} invalid row(s); first few:")
        for e in batch.errors[:5]:
            print(f"  row {e['row']}: {'; '.join(e['errors'])}")
    print(DISCLAIMER)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
