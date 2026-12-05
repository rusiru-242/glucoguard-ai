"""Download NHANES public-use Linked Mortality Files and the official R read-in program."""

from __future__ import annotations

from shared.data_acquisition.readers import lmf_specs_for
from shared.data_acquisition.runner import RunContext, fetch
from shared.data_acquisition.specs import lmf_program_spec, lmf_specs
from shared.utilities.download import DownloadResult
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

LMF_SETS = ("linked_mortality", "linked_mortality_neuropathy")


def run(ctx: RunContext, sets: tuple[str, ...] = LMF_SETS) -> list[DownloadResult]:
    results: list[DownloadResult] = []
    program = lmf_program_spec(ctx.cfg)
    # The R program comes first: the .dat validators use the column specs derived from it.
    program_result = fetch(ctx, program)
    results.append(program_result)
    col_specs = lmf_specs_for(ctx.root, program)
    if col_specs is None and not ctx.dry_run:
        log.warning("R read-in program unavailable; .dat files get basic checks only")

    for set_name in sets:
        specs = [s for s in lmf_specs(ctx.cfg, set_name) if s.path != program.path]
        log.info("Linked mortality set %s: %d files", set_name, len(specs))
        results.extend(fetch(ctx, spec, lmf_specs=col_specs) for spec in specs)
    return results
