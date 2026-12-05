"""Module B batch complication estimates: CSV/Excel in -> results CSV out.

Input columns use the friendly names of modules/complication_intelligence/prediction/schema.py
(e.g. age_years, diagnosed_diabetes, sex, hba1c, age_at_diagnosis, systolic_bp). Unknown columns
are ignored and listed. Every row gets an overall status and one status per complication; a bad
row never stops the batch. The exploratory CV-mortality model is added only with
--include-exploratory. Research prototype - not a clinical diagnosis tool.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import json  # noqa: E402

from modules.complication_intelligence.prediction.predictor import (  # noqa: E402
    DISCLAIMER,
    ModuleBPredictor,
)
from shared.utilities.logging_setup import setup_logging  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="input .csv or .xlsx file")
    parser.add_argument(
        "-o", "--output", default=None, help="results CSV (default <input>_results.csv)"
    )
    parser.add_argument("--models-dir", default=None, help="default models/module_b")
    parser.add_argument(
        "--include-exploratory",
        action="store_true",
        help="add the EXPLORATORY 5-year cardiovascular-mortality estimate",
    )
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    src = Path(args.input)
    out = Path(args.output) if args.output else src.with_name(f"{src.stem}_results.csv")
    predictor = ModuleBPredictor(models_dir=args.models_dir)
    batch = predictor.predict_batch(src, include_exploratory=args.include_exploratory)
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
