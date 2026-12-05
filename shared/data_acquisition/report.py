"""Plain-text summaries for download and verification runs."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from shared.data_acquisition.specs import DATASET_ORDER
from shared.utilities.download import DownloadResult


def format_table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Render a simple pipe-separated table with aligned columns."""
    body = [[str(c) for c in r] for r in rows]
    widths = [
        max(len(h), *(len(r[i]) for r in body)) if body else len(h) for i, h in enumerate(headers)
    ]

    def line(cells: Sequence[str]) -> str:
        return " | ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True))

    sep = "-+-".join("-" * w for w in widths)
    return "\n".join([line(list(headers)), sep, *(line(r) for r in body)])


def _ordered(keys: Iterable[str]) -> list[str]:
    keys = list(dict.fromkeys(keys))
    known = [k for k in DATASET_ORDER if k in keys]
    return known + sorted(k for k in keys if k not in DATASET_ORDER)


def download_summary(
    results: Sequence[DownloadResult], labels: dict[str, str], dry_run: bool = False
) -> str:
    """Table: dataset | files expected | downloaded | skipped | failed."""
    headers = ["dataset", "files expected", "downloaded", "skipped", "failed"]
    if dry_run:
        headers.insert(2, "would download")
    rows = []
    for key in _ordered(r.dataset for r in results):
        rs = [r for r in results if r.dataset == key]
        label = labels.get(key, key) + ("" if rs[0].required else " (optional)")
        counts = {s: sum(r.status == s for r in rs) for s in ("ok", "skipped", "failed", "dry_run")}
        row: list[object] = [label, len(rs), counts["ok"], counts["skipped"], counts["failed"]]
        if dry_run:
            row.insert(2, counts["dry_run"])
        rows.append(row)
    return format_table(headers, rows)


def failure_report(results: Sequence[DownloadResult], root: Path) -> str:
    """Exact URL and target path for every failed file, for manual download."""
    failed = [r for r in results if r.status == "failed"]
    if not failed:
        return ""
    lines = ["", "FAILED FILES - download manually in a browser and save to the path shown:"]
    for r in failed:
        tag = "REQUIRED" if r.required else "optional"
        try:
            rel = r.target.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = str(r.target)
        lines += [
            f"  [{tag}] {rel}",
            f"      URL:    {r.url}",
            f"      save as: {r.target}",
            f"      reason: {r.reason}",
        ]
        if r.dataset == "uci_readmission":
            lines.append(
                "      (UCI: download the .zip from the dataset page and extract "
                f"{r.target.name} into {r.target.parent})"
            )
    lines.append("Then re-run: python scripts/download_all.py  (existing valid files are kept)")
    return "\n".join(lines)


def download_exit_code(results: Sequence[DownloadResult]) -> int:
    """1 if any REQUIRED file failed; optional failures only warn."""
    return int(any(r.status == "failed" and r.required for r in results))
