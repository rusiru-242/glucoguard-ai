"""Verify every expected file, print row/column counts and update MANIFEST.json files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shared.data_acquisition.manifest import ManifestStore, mtime_utc
from shared.data_acquisition.readers import FileCheck, check_file, lmf_specs_for
from shared.data_acquisition.report import _ordered, format_table
from shared.data_acquisition.specs import FileSpec, all_specs, dataset_labels, lmf_program_spec
from shared.utilities.download import sha256_file


@dataclass
class VerifyRecord:
    spec: FileSpec
    check: FileCheck
    sha256: str | None = None
    bytes: int | None = None

    @property
    def present(self) -> bool:
        return self.sha256 is not None


def verify_all(cfg: dict[str, Any], root: Path, write_manifests: bool = True) -> list[VerifyRecord]:
    """Open and validate every expected file; update manifests for files that are present.

    Entries for files that are missing locally are left untouched (e.g. on a fresh clone).
    """
    col_specs = lmf_specs_for(root, lmf_program_spec(cfg))
    store = ManifestStore(root, cfg.get("manifests", {}))
    records: list[VerifyRecord] = []
    for spec in all_specs(cfg):
        path = spec.abs_path(root)
        check = check_file(spec, path, lmf_specs=col_specs)
        rec = VerifyRecord(spec, check)
        if path.is_file():
            rec.sha256, rec.bytes = sha256_file(path), path.stat().st_size
            manifest = store.get(spec.module)
            old = manifest.entries.get(spec.path, {})
            unchanged = old.get("sha256") == rec.sha256
            entry = manifest.upsert(
                spec.path,
                dataset=spec.dataset,
                required=spec.required,
                url=old.get("url") or spec.url,
                sha256=rec.sha256,
                bytes=rec.bytes,
                rows=check.rows,
                cols=check.cols,
                valid=check.valid,
                downloaded_at=(
                    old.get("downloaded_at")
                    if unchanged and old.get("downloaded_at")
                    else mtime_utc(path)
                ),
            )
            if check.problems:
                entry["problems"] = list(check.problems)
            else:
                entry.pop("problems", None)
        records.append(rec)
    if write_manifests:
        store.save_all()
    return records


def _fmt(n: int | None) -> str:
    return "-" if n is None else f"{n:,}"


def verify_report(records: list[VerifyRecord], cfg: dict[str, Any]) -> str:
    labels = dataset_labels(cfg)
    out: list[str] = []
    for key in _ordered(r.spec.dataset for r in records):
        rs = [r for r in records if r.spec.dataset == key]
        opt = "" if rs[0].spec.required else " (optional)"
        out.append(f"\n{labels.get(key, key)}{opt}")
        rows = []
        for r in rs:
            status = "OK" if r.check.valid else ("MISSING" if not r.present else "INVALID")
            rows.append(
                [
                    status,
                    r.spec.cycle or "",
                    r.spec.name,
                    _fmt(r.check.rows),
                    _fmt(r.check.cols),
                    "; ".join(r.check.problems),
                ]
            )
        out.append(format_table(["status", "cycle", "file", "rows", "cols", "problems"], rows))

    out.append("\nVerification summary")
    summary = []
    for key in _ordered(r.spec.dataset for r in records):
        rs = [r for r in records if r.spec.dataset == key]
        summary.append(
            [
                labels.get(key, key) + ("" if rs[0].spec.required else " (optional)"),
                len(rs),
                sum(r.present for r in rs),
                sum(r.check.valid for r in rs),
            ]
        )
    out.append(format_table(["dataset", "files expected", "present", "valid"], summary))
    return "\n".join(out)


def verify_exit_code(records: list[VerifyRecord]) -> int:
    """1 if any REQUIRED file is missing or invalid."""
    return int(any(r.spec.required and not r.check.valid for r in records))
