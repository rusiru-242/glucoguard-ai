"""Open each kind of data file and apply its validation rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from shared.data_acquisition.specs import FileSpec
from shared.utilities.download import ValidationError, looks_like_html
from shared.utilities.lmf import (
    LMFSpecError,
    load_specs_from_r_program,
    parse_r_fwf_specs,
    read_lmf,
)

XPT_MAGIC = b"HEADER RECORD*******LIBRARY HEADER RECORD!!!!!!!"


@dataclass
class FileCheck:
    """Result of opening and validating one file."""

    rows: int | None = None
    cols: int | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.problems


def is_xpt(path: Path) -> bool:
    with path.open("rb") as fh:
        return fh.read(len(XPT_MAGIC)) == XPT_MAGIC


def read_xpt(path: Path) -> pd.DataFrame:
    if not is_xpt(path):
        raise ValidationError("not a SAS transport (XPT) file")
    return pd.read_sas(path, format="xport", encoding="latin-1")


def _apply_frame_rules(df: pd.DataFrame, rules: dict[str, Any], check: FileCheck) -> None:
    check.rows, check.cols = int(df.shape[0]), int(df.shape[1])
    if "min_rows" in rules and check.rows < int(rules["min_rows"]):
        check.problems.append(f"expected at least {rules['min_rows']} rows, found {check.rows}")
    if "rows" in rules and check.rows != int(rules["rows"]):
        check.problems.append(f"expected {rules['rows']} rows, found {check.rows}")
    if "n_columns" in rules and check.cols != int(rules["n_columns"]):
        check.problems.append(f"expected {rules['n_columns']} columns, found {check.cols}")
    missing = [c for c in rules.get("required_columns", []) if c not in df.columns]
    if missing:
        check.problems.append(f"missing required columns: {missing}")


def check_file(
    spec: FileSpec, path: Path, lmf_specs: dict[str, tuple[int, int]] | None = None
) -> FileCheck:
    """Open ``path`` with the reader named in ``spec.validation`` and apply its rules.

    Never raises; problems are collected in :attr:`FileCheck.problems`.
    """
    rules = spec.validation
    reader = rules.get("reader", "csv")
    check = FileCheck()
    try:
        if not path.is_file():
            check.problems.append("file missing")
            return check
        if path.stat().st_size == 0:
            check.problems.append("file is empty")
            return check
        if looks_like_html(path):
            check.problems.append("file is an HTML page, not data")
            return check

        if reader == "xpt":
            _apply_frame_rules(read_xpt(path), rules, check)
        elif reader == "csv":
            _apply_frame_rules(pd.read_csv(path, low_memory=False), rules, check)
        elif reader == "csv_raw":
            text = path.read_text(encoding="utf-8", errors="replace")
            check.rows = sum(1 for line in text.splitlines() if line.strip())
            missing = [s for s in rules.get("contains", []) if s not in text]
            if missing:
                check.problems.append(f"missing expected content: {missing}")
        elif reader == "r_program":
            text = path.read_text(encoding="utf-8", errors="replace")
            marker = rules.get("section_marker") or "NHANES VERSION"
            specs = parse_r_fwf_specs(text, marker)
            check.cols = len(specs)
        elif reader == "lmf":
            if lmf_specs is None:
                check.problems.append("LMF column specs unavailable (R read-in program missing?)")
                return check
            _apply_frame_rules(read_lmf(path, lmf_specs), rules, check)
        else:
            check.problems.append(f"unknown reader {reader!r}")
    except (ValidationError, LMFSpecError) as exc:
        check.problems.append(str(exc))
    except Exception as exc:  # noqa: BLE001 - report, never crash verification
        check.problems.append(f"could not read file: {type(exc).__name__}: {exc}")
    return check


def lmf_specs_for(root: Path, program_spec: FileSpec) -> dict[str, tuple[int, int]] | None:
    """Column specs from the downloaded R program, or ``None`` if unavailable."""
    path = program_spec.abs_path(root)
    if not path.is_file():
        return None
    try:
        return load_specs_from_r_program(path)
    except (LMFSpecError, OSError):
        return None


def make_validator(spec: FileSpec, lmf_specs: dict[str, tuple[int, int]] | None = None) -> Any:
    """Return a downloader validator that raises :class:`ValidationError` on any problem.

    For LMF files without column specs only the downloader's basic checks apply.
    """
    if spec.validation.get("reader") == "lmf" and lmf_specs is None:
        return None

    def _validate(path: Path) -> None:
        check = check_file(spec, path, lmf_specs=lmf_specs)
        if check.problems:
            raise ValidationError("; ".join(check.problems))

    return _validate
