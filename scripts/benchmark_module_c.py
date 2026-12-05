"""Measure the Module C artifact: size on disk, load time, 1-row and 10,000-row latency.

Uses VALIDATION rows only. Compresses the artifact with joblib only if it is larger than
--compress-above-mb (default 200). Writes the numbers to metadata.json (`artifact_performance`)
and to a marked section of reports/module_c/validation_report.md.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from modules.hospital_outcome.prediction.predictor import LABEL, ModuleCPredictor  # noqa: E402
from modules.hospital_outcome.training.benchmark import (  # noqa: E402
    apply_compression,
    measure,
    report_section,
    update_metadata,
    update_report,
)
from modules.hospital_outcome.training.data import (  # noqa: E402
    load_data_config,
    load_split,
    load_training_config,
)
from shared.utilities.logging_setup import setup_logging  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--compress-above-mb", type=float, default=200.0)
    parser.add_argument("--compress-level", type=int, default=3)
    parser.add_argument("--rows", type=int, default=10_000)
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args(argv)
    setup_logging(args.log_level)

    cfg = load_training_config()
    model_dir = ROOT / cfg["output"]["models_dir"] / LABEL
    model_path, meta_path = model_dir / "model.joblib", model_dir / "metadata.json"
    predictor = ModuleCPredictor(root=ROOT)
    compressed = model_path.stat().st_size / 1e6 > args.compress_above_mb
    if compressed:
        apply_compression(predictor, model_path, meta_path, args.compress_level)
        predictor = ModuleCPredictor(root=ROOT)

    val = load_split("val", load_data_config(cfg), ROOT)
    perf = measure(predictor, model_path, val, args.rows, compress_level=args.compress_level)
    perf["compress_above_mb"] = args.compress_above_mb
    perf["compressed"] = compressed
    update_metadata(meta_path, perf)
    update_report(ROOT / cfg["output"]["report"], report_section(perf))

    n = perf["batch_rows"]
    c = perf["compression_check"]
    print(f"model.joblib          {perf['size_mb']:.1f} MB (compressed: {compressed})")
    print(f"load                  {perf['load_seconds_median']:.3f} s")
    print(f"predict 1 row         {perf['predict_one_seconds_median'] * 1000:.1f} ms")
    print(f"predict {n:,} rows   {perf[f'predict_batch_{n}_seconds_median']:.2f} s (predictor)")
    print(f"                      {perf[f'model_only_{n}_seconds_median']:.2f} s (model only)")
    print(
        f"compression check     level {c['joblib_compress_level']}: {c['size_mb']:.1f} MB, "
        f"load {c['load_seconds_median']:.3f} s, dump {c['dump_seconds']:.2f} s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
