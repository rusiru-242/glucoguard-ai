"""Safe CSV / Excel reading for batch predictors.

pandas' default missing-value list turns the text "None", "NULL", "null", "NA" and others into
missing values. That is wrong for model inputs where those words are real values (Module C:
``max_glu_serum`` / ``A1Cresult`` "None" = lab test not done; "NULL" = an IDS_mapping admission
type / discharge / source description) and for identifiers (a patient ID "NA" would be lost).

:func:`read_table` therefore treats only :data:`BLANK_MARKERS` as missing, and never treats any
text in a ``keep_text`` column (default: ``patient_id``) as missing; empty cells stay empty
strings there and the predictors turn them into ``None``. "None" / "NULL" / "null" are never
blank markers: in a numeric field they now fail validation (row ``invalid``) instead of being
silently treated as missing.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pandas as pd

BLANK_MARKERS: tuple[str, ...] = ("", "NA", "N/A", "n/a", "NaN", "nan", "#N/A")
TABLE_SUFFIXES = (".csv", ".xlsx", ".xls")


def read_table(path: str | Path, keep_text: Iterable[str] = ("patient_id",)) -> pd.DataFrame:
    """CSV / Excel -> DataFrame with only :data:`BLANK_MARKERS` read as missing.

    ``keep_text`` columns are read as strings with no missing-value markers at all.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        raise ValueError(f"unsupported file type {suffix!r}; use .csv or .xlsx")
    reader = pd.read_csv if suffix == ".csv" else pd.read_excel
    header = reader(p, nrows=0)
    protected = [str(c) for c in header.columns if str(c) in set(keep_text)]
    markers = {str(c): list(BLANK_MARKERS) for c in header.columns if str(c) not in protected}
    df = reader(
        p,
        dtype={c: "string" for c in protected},
        keep_default_na=False,
        na_values=markers,
    )
    for c in protected:  # Excel blank cells still arrive as <NA>; normalise to ""
        df[c] = df[c].fillna("")
    return df


__all__ = ["BLANK_MARKERS", "TABLE_SUFFIXES", "read_table"]
