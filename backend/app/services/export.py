"""Spreadsheet-safe downloads: neutralise cells a spreadsheet would run as formulas.

A results cell such as a caller's ``patient_id`` of ``=HYPERLINK(...)`` would execute when the
CSV / XLSX is opened in Excel or LibreOffice (CSV / formula injection, OWASP). Text cells that
start with ``=``, ``+``, ``-``, ``@``, tab or carriage return get a leading apostrophe. Numbers
are left alone, and the stored parquet keeps the raw values; the web UI strips the apostrophe
for display (frontend/src/lib/csv.ts).
"""

from __future__ import annotations

import pandas as pd

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def escape_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def escape_formulas(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of ``df`` with risky text cells prefixed; non-text columns are untouched."""
    out = df.copy()
    for c in out.columns:
        col = out[c]
        if col.dtype == object or pd.api.types.is_string_dtype(col.dtype):
            out[c] = col.map(escape_cell, na_action="ignore")
    return out


__all__ = ["FORMULA_PREFIXES", "escape_cell", "escape_formulas"]
