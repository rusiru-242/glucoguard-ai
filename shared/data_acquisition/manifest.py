"""Per-module ``MANIFEST.json`` files: provenance and checksums of downloaded data.

Download runs record ``url``/``sha256``/``bytes``/``downloaded_at``; verification adds
``rows``/``cols``/``valid``. The files are committed so later runs can skip unchanged files.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MANIFEST_FIELDS = (
    "file",
    "dataset",
    "required",
    "url",
    "sha256",
    "bytes",
    "rows",
    "cols",
    "valid",
    "problems",
    "downloaded_at",
)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def mtime_utc(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(microsecond=0).isoformat()


class Manifest:
    """In-memory manifest keyed by file path (relative to the project root)."""

    def __init__(self, path: Path, module: str, entries: dict[str, dict[str, Any]] | None = None):
        self.path = path
        self.module = module
        self.entries: dict[str, dict[str, Any]] = entries or {}

    @classmethod
    def load(cls, path: Path, module: str) -> Manifest:
        if not path.is_file():
            return cls(path, module)
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = {e["file"]: e for e in data.get("files", [])}
        return cls(path, data.get("module", module), entries)

    def sha256(self, file: str) -> str | None:
        entry = self.entries.get(file)
        return entry.get("sha256") if entry else None

    def upsert(self, file: str, **fields: Any) -> dict[str, Any]:
        entry = self.entries.setdefault(file, {"file": file})
        entry.update({k: v for k, v in fields.items() if k in MANIFEST_FIELDS})
        return entry

    def remove(self, file: str) -> None:
        self.entries.pop(file, None)

    def to_dict(self) -> dict[str, Any]:
        files = [
            {k: e.get(k) for k in MANIFEST_FIELDS if k in e}
            for _, e in sorted(self.entries.items())
        ]
        return {"module": self.module, "files": files}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"
        if self.path.is_file() and self.path.read_text(encoding="utf-8") == text:
            return  # unchanged: keep the file (and git) quiet
        self.path.write_text(text, encoding="utf-8", newline="\n")


class ManifestStore:
    """Lazily loads one :class:`Manifest` per module."""

    def __init__(self, root: Path, manifest_paths: dict[str, str]):
        self.root = root
        self.paths = manifest_paths
        self._cache: dict[str, Manifest] = {}

    def get(self, module: str) -> Manifest:
        if module not in self._cache:
            rel = self.paths.get(module, f"datasets/{module}/MANIFEST.json")
            self._cache[module] = Manifest.load(self.root / rel, module)
        return self._cache[module]

    def save_all(self) -> None:
        for manifest in self._cache.values():
            manifest.save()
