"""Download every GlucoGuard AI dataset, verify it and print a summary.

Runs NHANES, linked mortality, UCI 130-US and Pima downloads in order, then verification.
Idempotent: files that already exist with a matching checksum are skipped.
Exit code 1 if any REQUIRED file failed; optional sets (neuropathy) only warn.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

from shared.data_acquisition import linked_mortality, nhanes, pima, uci  # noqa: E402
from shared.data_acquisition.cli import (  # noqa: E402
    build_parser,
    make_context,
    print_download_results,
)
from shared.data_acquisition.report import download_exit_code  # noqa: E402
from shared.data_acquisition.verify import (  # noqa: E402
    verify_all,
    verify_exit_code,
    verify_report,
)
from shared.utilities.download import DownloadResult  # noqa: E402
from shared.utilities.logging_setup import get_logger  # noqa: E402

STEPS = (
    ("NHANES", nhanes.run),
    ("Linked mortality", linked_mortality.run),
    ("UCI Diabetes 130-US", uci.run),
    ("Pima Indians", pima.run),
)


def main(argv: list[str] | None = None) -> int:
    args = build_parser(__doc__.splitlines()[0]).parse_args(argv)
    ctx = make_context(args)
    log = get_logger("download_all")

    results: list[DownloadResult] = []
    crashed = False
    for name, runner in STEPS:
        log.info("=== %s ===", name)
        try:
            results.extend(runner(ctx))
        except Exception:  # a runner bug must not stop the other datasets
            log.exception("%s step crashed", name)
            crashed = True

    print_download_results(ctx, results)

    print("\n=== Verification ===")
    records = verify_all(ctx.cfg, ctx.root, write_manifests=not ctx.dry_run)
    print(verify_report(records, ctx.cfg))

    code = download_exit_code(results) or int(crashed)
    if not ctx.dry_run:
        code = code or verify_exit_code(records)
    print("\nRESULT:", "OK" if code == 0 else "FAILED (see above)")
    return code


if __name__ == "__main__":
    sys.exit(main())
