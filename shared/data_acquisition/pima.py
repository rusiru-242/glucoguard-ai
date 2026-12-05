"""Download the Pima Indians Diabetes dataset (limited external sanity check for Module A)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shared.data_acquisition.fallback import write_validated
from shared.data_acquisition.readers import make_validator
from shared.data_acquisition.runner import RunContext, fetch
from shared.data_acquisition.specs import pima_specs
from shared.utilities.download import DownloadResult
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)


def _openml_writer(p: dict[str, Any]):  # type: ignore[no-untyped-def]
    def _write(part: Path) -> None:
        from sklearn.datasets import fetch_openml

        bunch = fetch_openml(data_id=int(p["openml_data_id"]), as_frame=True, parser="auto")
        df = bunch.frame.rename(columns=dict(p["openml_rename"]))
        outcome = df["Outcome"].astype(str).map(dict(p["openml_outcome_map"]))
        if outcome.isna().any():
            raise ValueError("unexpected OpenML class labels")
        df["Outcome"] = outcome.astype(int)
        df.to_csv(part, index=False)

    return _write


def run(ctx: RunContext) -> list[DownloadResult]:
    p = ctx.cfg["pima"]
    (spec,) = pima_specs(ctx.cfg)
    result = fetch(ctx, spec)
    if result.status == "failed":
        log.warning(
            "primary Pima source failed (%s); trying OpenML id %s",
            result.reason,
            p["openml_data_id"],
        )
        write_validated(
            spec.abs_path(ctx.root),
            _openml_writer(p),
            make_validator(spec),
            result,
            source=f"sklearn.datasets.fetch_openml(data_id={p['openml_data_id']})",
        )
        ctx.record(spec, result)
    return [result]
