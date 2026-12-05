"""Download NHANES XPT files (2011-2023 cycles and the optional 1999-2004 neuropathy set)."""

from __future__ import annotations

from shared.data_acquisition.runner import RunContext, fetch
from shared.data_acquisition.specs import nhanes_specs
from shared.utilities.download import DownloadResult
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

NHANES_SETS = ("nhanes", "nhanes_neuropathy")


def run(ctx: RunContext, sets: tuple[str, ...] = NHANES_SETS) -> list[DownloadResult]:
    results: list[DownloadResult] = []
    for set_name in sets:
        specs = nhanes_specs(ctx.cfg, set_name)
        log.info("NHANES set %s: %d files", set_name, len(specs))
        results.extend(fetch(ctx, spec) for spec in specs)
    return results
