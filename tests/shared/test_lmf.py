from pathlib import Path

import pandas as pd
import pytest

from shared.utilities.lmf import (
    LMF_COLUMNS,
    LMFSpecError,
    load_specs_from_r_program,
    parse_r_fwf_specs,
    read_lmf,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
R_PROGRAM = FIXTURES / "R_ReadInProgram_excerpt.R"
DAT = FIXTURES / "NHANES_TEST_MORT_2019_PUBLIC.dat"


def test_specs_come_from_nhanes_block_not_nhis() -> None:
    specs = load_specs_from_r_program(R_PROGRAM)
    assert "PUBLICID" not in specs and "WGT_NEW" not in specs
    assert specs["SEQN"] == (1, 6)
    assert specs["PERMTH_EXM"] == (46, 48)
    assert set(LMF_COLUMNS) <= set(specs)


def test_read_lmf_parses_values_and_missing() -> None:
    df = read_lmf(DAT, load_specs_from_r_program(R_PROGRAM))
    assert list(df.columns) == list(LMF_COLUMNS)
    assert len(df) == 3
    assert all(str(t) == "Int64" for t in df.dtypes)

    alive, dead, child = (df.iloc[i] for i in range(3))
    assert (alive.SEQN, alive.ELIGSTAT, alive.MORTSTAT) == (62161, 1, 0)
    assert pd.isna(alive.UCOD_LEADING)
    assert (alive.PERMTH_INT, alive.PERMTH_EXM) == (113, 110)
    assert (dead.MORTSTAT, dead.UCOD_LEADING, dead.DIABETES, dead.HYPERTEN) == (1, 1, 1, 0)
    assert child.ELIGSTAT == 2
    assert df.loc[2, ["MORTSTAT", "PERMTH_INT", "PERMTH_EXM"]].isna().all()


def test_missing_section_marker_raises() -> None:
    with pytest.raises(LMFSpecError, match="marker"):
        parse_r_fwf_specs("fwf_cols(seqn = c(1,6))")


def test_missing_required_column_raises() -> None:
    with pytest.raises(LMFSpecError, match="missing columns"):
        read_lmf(DAT, {"SEQN": (1, 6)})


def test_invalid_position_raises() -> None:
    text = "#NHANES VERSION#\nfwf_cols(seqn = c(6,1))"
    with pytest.raises(LMFSpecError, match="invalid position"):
        parse_r_fwf_specs(text)
