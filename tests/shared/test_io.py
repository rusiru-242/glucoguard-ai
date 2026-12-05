"""Safe batch-file reader: only explicit blank markers are missing; text values survive."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from shared.utilities.io import BLANK_MARKERS, read_table

ROWS = "patient_id,value,category\nNA,1.5,None\nNone,NA,NULL\nNULL,,null\n,N/A,Norm\n"


@pytest.mark.parametrize("suffix", [".csv", ".xlsx"])
def test_text_values_survive_and_only_markers_are_missing(tmp_path: Path, suffix: str) -> None:
    src = tmp_path / "src.csv"
    src.write_text(ROWS, encoding="utf-8")
    path = src
    if suffix == ".xlsx":
        path = tmp_path / "in.xlsx"
        pd.read_csv(src, keep_default_na=False, dtype=str).replace("", None).to_excel(
            path, index=False
        )
    df = read_table(path)
    assert list(df["patient_id"]) == ["NA", "None", "NULL", ""]
    assert list(df["category"]) == ["None", "NULL", "null", "Norm"]
    assert df["value"].iloc[0] == 1.5 and df["value"].iloc[1:].isna().all()
    assert "None" not in BLANK_MARKERS and "NULL" not in BLANK_MARKERS


def test_unknown_file_type_is_refused(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        read_table(p)
