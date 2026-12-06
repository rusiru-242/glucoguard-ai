"""Upload checks: file type by extension AND content, size limit, readable table, row limit."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pandas as pd
from fastapi import UploadFile

from backend.app.errors import APIError
from shared.utilities.io import read_table

ALLOWED = {".csv": "csv", ".xlsx": "xlsx"}
ZIP_MAGIC = b"PK\x03\x04"
CHUNK = 1 << 20


def file_type(filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise APIError(
            415,
            "Unsupported file type",
            "Upload a .csv or .xlsx file (use GET /templates/...).",
            "unsupported-file-type",
        )
    return ALLOWED[suffix]


async def save_limited(upload: UploadFile, dest: Path, max_bytes: int) -> int:
    """Stream the upload to ``dest``; 413 (and nothing kept) if it exceeds ``max_bytes``."""
    size = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with dest.open("wb") as fh:
            while chunk := await upload.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise APIError(
                        413,
                        "File too large",
                        f"The file exceeds the {max_bytes // (1024 * 1024)} MB limit.",
                        "file-too-large",
                    )
                fh.write(chunk)
    except APIError:
        dest.unlink(missing_ok=True)
        raise
    if size == 0:
        dest.unlink(missing_ok=True)
        raise APIError(422, "Empty file", "The uploaded file is empty.", "empty-file")
    return size


def check_content(path: Path, kind: str) -> None:
    """The bytes must match the extension: a real XLSX workbook, or text CSV."""
    head = path.read_bytes()[:65536]
    if kind == "xlsx":
        ok = head.startswith(ZIP_MAGIC) and zipfile.is_zipfile(path)
        if ok:
            with zipfile.ZipFile(path) as z:
                ok = "xl/workbook.xml" in z.namelist()
    else:
        ok = not head.startswith(ZIP_MAGIC) and b"\x00" not in head
        if ok:
            try:
                head.decode("utf-8-sig")
            except UnicodeDecodeError as exc:  # a cut multi-byte char at the end is fine
                ok = exc.start >= len(head) - 4
    if not ok:
        raise APIError(
            415,
            "File content does not match its type",
            f"The file is not a valid {kind.upper()} file (CSV must be UTF-8 text).",
            "content-mismatch",
        )


def read_upload(path: Path) -> pd.DataFrame:
    try:
        return read_table(path)
    except Exception as exc:
        raise APIError(
            422,
            "Unreadable file",
            f"The file could not be read as a table ({type(exc).__name__}).",
            "unreadable-file",
        ) from exc


__all__ = ["ALLOWED", "check_content", "file_type", "read_upload", "save_limited"]
