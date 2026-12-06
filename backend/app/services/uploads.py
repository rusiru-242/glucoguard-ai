"""Upload checks: file type by extension AND content, size limit, readable table, row limit.

XLSX files are also checked before any parser expands them: no macros, embedded objects or
external links; bounded unpacked size, entry count and compression ratio (zip bombs); bounded
cell and column counts. CSV must be UTF-8 throughout (checked in full, not only the head).
"""

from __future__ import annotations

import codecs
import zipfile
from pathlib import Path

import pandas as pd
from fastapi import UploadFile

from backend.app.errors import APIError
from shared.utilities.io import read_table

ALLOWED = {".csv": "csv", ".xlsx": "xlsx"}
ZIP_MAGIC = b"PK\x03\x04"
NUL = b"\x00"
CHUNK = 1 << 20
MAX_ZIP_ENTRIES = 1_000
MAX_COMPRESSION_RATIO = 200  # per entry; ordinary sheets compress about 5-30x
# parts a data template never needs: macros, embedded OLE objects / ActiveX, external links
FORBIDDEN_PARTS = ("xl/vbaproject.bin", "xl/embeddings/", "xl/activex/", "xl/externallinks/")
MACRO_TYPES = (b"macroenabled", b"vbaproject")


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


def _mismatch(kind: str, detail: str | None = None) -> APIError:
    return APIError(
        415,
        "File content does not match its type",
        detail or f"The file is not a valid {kind.upper()} file (CSV must be UTF-8 text).",
        "content-mismatch",
    )


def _too_big(detail: str) -> APIError:
    return APIError(413, "File too large", detail, "file-too-large")


def _too_many_columns(n: int, limit: int) -> APIError:
    return APIError(
        422, "Too many columns", f"The file has {n} columns; the limit is {limit}.", "column-limit"
    )


def _unreadable(exc: Exception) -> APIError:
    return APIError(
        422,
        "Unreadable file",
        f"The file could not be read as a table ({type(exc).__name__}).",
        "unreadable-file",
    )


def check_content(path: Path, kind: str) -> None:
    """The bytes must match the extension: a real XLSX workbook, or UTF-8 text CSV."""
    with path.open("rb") as fh:
        head = fh.read(65536)
    if kind == "xlsx":
        if not (head.startswith(ZIP_MAGIC) and zipfile.is_zipfile(path)):
            raise _mismatch(kind)
        with zipfile.ZipFile(path) as z:
            if "xl/workbook.xml" not in z.namelist():
                raise _mismatch(kind)
        return
    if head.startswith(ZIP_MAGIC) or not _is_utf8_text(path):
        raise _mismatch(kind)


def _is_utf8_text(path: Path) -> bool:
    """Decode the whole file incrementally (a UTF-8 BOM is allowed); no NUL bytes."""
    dec = codecs.getincrementaldecoder("utf-8-sig")()
    try:
        with path.open("rb") as fh:
            while chunk := fh.read(CHUNK):
                if NUL in chunk:
                    return False
                dec.decode(chunk)
            dec.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True


def check_xlsx_safety(
    path: Path, max_unpacked_bytes: int, max_cells: int, max_columns: int
) -> None:
    """Refuse macro-enabled / object-bearing workbooks and zip bombs before pandas opens them."""
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = {i.filename.lower(): i for i in infos}
        if any(n.startswith(FORBIDDEN_PARTS) for n in names):
            raise _mismatch(
                "xlsx",
                "Workbooks with macros, embedded objects or external links are not accepted; "
                "save the data as a plain .xlsx or .csv.",
            )
        types = names.get("[content_types].xml")
        if (
            types is not None
            and types.file_size < CHUNK
            and any(m in z.read(types).lower() for m in MACRO_TYPES)
        ):
            raise _mismatch("xlsx", "Macro-enabled workbooks are not accepted.")
        if len(infos) > MAX_ZIP_ENTRIES:
            raise _too_big("The workbook has too many internal parts.")
        if sum(i.file_size for i in infos) > max_unpacked_bytes:
            raise _too_big(
                f"The workbook unpacks to more than {max_unpacked_bytes // (1024 * 1024)} MB."
            )
        for i in infos:
            if i.compress_size and i.file_size / i.compress_size > MAX_COMPRESSION_RATIO:
                raise _too_big("The workbook is compressed suspiciously well (possible zip bomb).")
    _check_cells(path, max_cells, max_columns)


def _check_cells(path: Path, max_cells: int, max_columns: int) -> None:
    """Count the cells of the first sheet (the one pandas reads), streaming."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise _unreadable(exc) from exc
    try:
        if not wb.worksheets:
            raise APIError(422, "Empty file", "The workbook has no sheets.", "empty-file")
        cells = 0
        for row in wb.worksheets[0].iter_rows(values_only=True):
            if len(row) > max_columns:
                raise _too_many_columns(len(row), max_columns)
            cells += len(row)
            if cells > max_cells:
                raise _too_big(f"The workbook has more than {max_cells:,} cells.")
    finally:
        wb.close()


def check_columns(df: pd.DataFrame, max_columns: int) -> None:
    if df.shape[1] > max_columns:
        raise _too_many_columns(df.shape[1], max_columns)


def read_upload(path: Path) -> pd.DataFrame:
    try:
        return read_table(path)
    except Exception as exc:
        raise _unreadable(exc) from exc


__all__ = [
    "ALLOWED",
    "check_columns",
    "check_content",
    "check_xlsx_safety",
    "file_type",
    "read_upload",
    "save_limited",
]
