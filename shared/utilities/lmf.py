"""Parse NCHS public-use Linked Mortality Files (LMF) for NHANES.

Column positions are never hard-coded: they are read from the NHANES section of the official
R read-in program (``R_ReadInProgramAllSurveys.R``), which declares them as
``read_fwf(..., fwf_cols(seqn = c(1,6), eligstat = c(15,15), ...))`` with 1-based, inclusive
positions.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

#: Columns we require from the NHANES LMF (upper-case, as used downstream).
LMF_COLUMNS: tuple[str, ...] = (
    "SEQN",
    "ELIGSTAT",
    "MORTSTAT",
    "UCOD_LEADING",
    "DIABETES",
    "HYPERTEN",
    "PERMTH_INT",
    "PERMTH_EXM",
)

NHANES_SECTION_MARKER = "NHANES VERSION"

_SPEC_RE = re.compile(r"(\w+)\s*=\s*c\(\s*(\d+)\s*,\s*(\d+)\s*\)")


class LMFSpecError(ValueError):
    """Raised when column specs cannot be derived from the R read-in program."""


def _balanced_call_body(text: str, start: int) -> str:
    """Return the text inside the parentheses that open at ``text[start]``."""
    if text[start] != "(":
        raise LMFSpecError("expected '(' after fwf_cols")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i]
    raise LMFSpecError("unbalanced parentheses in fwf_cols(...)")


def parse_r_fwf_specs(
    r_text: str, section_marker: str = NHANES_SECTION_MARKER
) -> dict[str, tuple[int, int]]:
    """Extract ``{COLUMN: (start, end)}`` (1-based, inclusive) from the R read-in program.

    Uses the first ``fwf_cols(...)`` call after ``section_marker``.
    """
    marker_at = r_text.find(section_marker)
    if marker_at < 0:
        raise LMFSpecError(f"section marker {section_marker!r} not found in R program")
    call_at = r_text.find("fwf_cols", marker_at)
    if call_at < 0:
        raise LMFSpecError("no fwf_cols(...) call found after the NHANES section marker")
    paren_at = r_text.find("(", call_at)
    body = _balanced_call_body(r_text, paren_at)

    specs: dict[str, tuple[int, int]] = {}
    for name, start, end in _SPEC_RE.findall(body):
        s, e = int(start), int(end)
        if s < 1 or e < s:
            raise LMFSpecError(f"invalid position for {name}: c({s},{e})")
        specs[name.upper()] = (s, e)
    if not specs:
        raise LMFSpecError("fwf_cols(...) contained no column specs")
    return specs


def load_specs_from_r_program(path: Path | str) -> dict[str, tuple[int, int]]:
    """Read the R program at ``path`` and return its NHANES column specs."""
    return parse_r_fwf_specs(Path(path).read_text(encoding="utf-8", errors="replace"))


def read_lmf(
    dat_path: Path | str,
    specs: dict[str, tuple[int, int]],
    columns: tuple[str, ...] = LMF_COLUMNS,
) -> pd.DataFrame:
    """Read an NHANES LMF ``.dat`` file into a DataFrame of nullable integers.

    Blank or ``.`` fields become ``<NA>``. Raises :class:`LMFSpecError` if ``specs`` lacks any
    of ``columns``.
    """
    missing = [c for c in columns if c not in specs]
    if missing:
        raise LMFSpecError(f"R program specs are missing columns: {missing}")

    colspecs = [(specs[c][0] - 1, specs[c][1]) for c in columns]  # -> 0-based, half-open
    raw = pd.read_fwf(
        dat_path,
        colspecs=colspecs,
        names=list(columns),
        dtype=str,
        header=None,
        na_values=["", "."],
        keep_default_na=False,
    )
    out = pd.DataFrame(index=raw.index)
    for col in columns:
        out[col] = pd.to_numeric(raw[col].str.strip(), errors="coerce").astype("Int64")
    if out["SEQN"].isna().any():
        raise LMFSpecError("SEQN could not be parsed for some rows; is this an NHANES LMF?")
    return out
