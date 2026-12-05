"""Write files produced by a library fallback (not a plain download) atomically."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from shared.utilities.download import DownloadResult, sha256_file


def write_validated(
    target: Path,
    writer: Callable[[Path], None],
    validator: Callable[[Path], None] | None,
    result: DownloadResult,
    source: str,
) -> DownloadResult:
    """Run ``writer`` into ``<target>.part``, validate, rename into place; fill ``result``."""
    part = target.with_name(target.name + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        writer(part)
        if validator is not None:
            validator(part)
        os.replace(part, target)
    except Exception as exc:  # noqa: BLE001 - fallback failures are reported, not raised
        part.unlink(missing_ok=True)
        result.status = "failed"
        result.reason = f"{result.reason}; {source} failed: {type(exc).__name__}: {exc}"
        return result
    result.status, result.url = "ok", source
    result.sha256, result.bytes = sha256_file(target), target.stat().st_size
    result.reason = f"downloaded via fallback ({source})"
    return result
