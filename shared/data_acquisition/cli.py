"""Command-line helpers shared by the scripts in ``scripts/``."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence

from shared.data_acquisition.report import (
    download_exit_code,
    download_summary,
    failure_report,
)
from shared.data_acquisition.runner import RunContext
from shared.data_acquisition.specs import dataset_labels, load_datasets_config
from shared.utilities.download import DownloadResult
from shared.utilities.logging_setup import setup_logging
from shared.utilities.paths import get_project_root

Runner = Callable[[RunContext], list[DownloadResult]]


def build_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be downloaded; no network, no writes",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download even if a valid file with matching checksum exists",
    )
    parser.add_argument(
        "--config", default=None, help="datasets config (default: configs/datasets.yaml)"
    )
    parser.add_argument("--log-level", default=None, help="DEBUG, INFO, WARNING, ...")
    return parser


def make_context(args: argparse.Namespace) -> RunContext:
    setup_logging(args.log_level)
    return RunContext(
        cfg=load_datasets_config(args.config),
        root=get_project_root(),
        force=args.force,
        dry_run=args.dry_run,
    )


def print_download_results(ctx: RunContext, results: list[DownloadResult]) -> None:
    title = "Download summary" + (" (DRY RUN - nothing downloaded)" if ctx.dry_run else "")
    print(f"\n{title}")
    print(download_summary(results, dataset_labels(ctx.cfg), dry_run=ctx.dry_run))
    report = failure_report(results, ctx.root)
    if report:
        print(report)


def run_single(runner: Runner, description: str, argv: Sequence[str] | None = None) -> int:
    """Entry point for one dataset script."""
    args = build_parser(description).parse_args(argv)
    ctx = make_context(args)
    results = runner(ctx)
    print_download_results(ctx, results)
    return download_exit_code(results)
