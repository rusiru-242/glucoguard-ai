import numpy as np
import pandas as pd
import pytest

from shared.data_processing.labels import apply_label
from shared.data_processing.rules import RuleError, evaluate


def _label(spec: dict, **cols: list) -> tuple[list, list]:
    lab, crit = apply_label(pd.DataFrame(cols), spec)
    return (
        [None if pd.isna(v) else int(v) for v in lab],
        [None if pd.isna(v) else v for v in crit],
    )


@pytest.mark.parametrize(
    ("hba1c", "fpg", "expected", "criterion"),
    [
        (5.69, np.nan, 0, "none"),
        (5.7, np.nan, 1, "hba1c"),
        (5.6, 99.0, 0, "none"),
        (5.6, 100.0, 0, "none"),  # primary label ignores FPG
        (5.6, 250.0, 0, "none"),
        (5.8, 100.0, 1, "hba1c"),
        (np.nan, 120.0, None, None),  # no HbA1c -> undefined
    ],
)
def test_elevated_risk_is_hba1c_only(
    cfg_a: dict, hba1c: float, fpg: float, expected: int | None, criterion: str | None
) -> None:
    lab, crit = _label(cfg_a["labels"]["elevated_risk"], LBXGH=[hba1c], LBXGLU=[fpg])
    assert lab == [expected] and crit == [criterion]


@pytest.mark.parametrize(
    ("hba1c", "fpg", "expected"),
    [(6.49, np.nan, 0), (6.5, np.nan, 1), (6.0, 126.0, 0), (6.49, 300.0, 0), (np.nan, 130.0, None)],
)
def test_undiagnosed_diabetes_is_hba1c_only(
    cfg_a: dict, hba1c: float, fpg: float, expected: int | None
) -> None:
    lab, _ = _label(cfg_a["labels"]["undiagnosed_diabetes"], LBXGH=[hba1c], LBXGLU=[fpg])
    assert lab == [expected]


@pytest.mark.parametrize(
    ("hba1c", "fpg", "expected", "criterion"),
    [
        (5.69, np.nan, None, None),  # outside the fasting subsample -> undefined
        (5.7, np.nan, None, None),  # even when HbA1c alone would be positive
        (5.69, 99.0, 0, "none"),
        (5.69, 100.0, 1, "fpg"),
        (5.7, 99.0, 1, "hba1c"),
        (5.8, 100.0, 1, "hba1c+fpg"),
        (np.nan, 120.0, 1, "fpg"),  # any criterion fires (cohort requires HbA1c anyway)
        (np.nan, 90.0, None, None),  # a negative needs both measures
    ],
)
def test_elevated_risk_fpg_fasting_subsample_only(
    cfg_a: dict, hba1c: float, fpg: float, expected: int | None, criterion: str | None
) -> None:
    lab, crit = _label(cfg_a["labels"]["elevated_risk_fpg"], LBXGH=[hba1c], LBXGLU=[fpg])
    assert lab == [expected] and crit == [criterion]


@pytest.mark.parametrize(
    ("hba1c", "fpg", "expected"),
    [(6.5, np.nan, None), (6.49, 125.0, 0), (6.49, 126.0, 1), (6.5, 125.0, 1)],
)
def test_undiagnosed_diabetes_fpg_boundaries(
    cfg_a: dict, hba1c: float, fpg: float, expected: int | None
) -> None:
    lab, _ = _label(cfg_a["labels"]["undiagnosed_diabetes_fpg"], LBXGH=[hba1c], LBXGLU=[fpg])
    assert lab == [expected]


def test_primary_labels_do_not_use_fpg(cfg_a: dict) -> None:
    for name in ("elevated_risk", "undiagnosed_diabetes"):
        cols = {c["column"] for c in cfg_a["labels"][name]["criteria"]}
        assert cols == {"LBXGH"}, name
    assert cfg_a["primary_label"] == "elevated_risk"
    assert cfg_a["split"]["stratify_by"] == "elevated_risk"


def test_population_rule_restricts_label() -> None:
    spec = {
        "population": [{"column": "g", "op": "==", "value": 1}],
        "criteria": [{"name": "x", "column": "x", "op": ">=", "value": 1}],
        "requires": ["x"],
    }
    lab, crit = _label(spec, g=[1, 1, 0, 0], x=[1, 0, 1, 0])
    assert lab == [1, 0, None, None] and crit == ["x", "none", None, None]


@pytest.mark.parametrize(
    ("uacr", "egfr", "expected", "criterion"),
    [
        (29.9, 60.0, 0, "none"),  # eGFR 60 is not < 60
        (30.0, 90.0, 1, "uacr"),
        (10.0, 59.9, 1, "egfr"),
        (45.0, 40.0, 1, "uacr+egfr"),
        (10.0, np.nan, None, None),  # negative requires both measurements
        (35.0, np.nan, 1, "uacr"),
    ],
)
def test_kidney_boundaries(
    cfg_b: dict, uacr: float, egfr: float, expected: int | None, criterion: str | None
) -> None:
    spec = cfg_b["complications"]["kidney"]["label"]
    lab, crit = _label(spec, URDACT=[uacr], egfr_ckd_epi_2021=[egfr])
    assert lab == [expected] and crit == [criterion]


def test_cardiovascular_any_and_requires_all(cfg_b: dict) -> None:
    spec = cfg_b["complications"]["cardiovascular"]["label"]
    cols = {c: [2.0, 2.0, 2.0] for c in ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F"]}
    cols["MCQ160E"] = [1.0, 2.0, np.nan]
    cols["MCQ160F"] = [1.0, 2.0, 2.0]
    lab, crit = _label(spec, **cols)
    assert lab == [1, 0, None] and crit[0] == "heart_attack+stroke"


def test_neuropathy_rule(cfg_b: dict) -> None:
    spec = cfg_b["complications"]["neuropathy"]["label"]
    lab, _ = _label(spec, LEALPN=[0.0, 1.0, 0.0, np.nan], LEARPN=[0.0, 0.0, 3.0, 0.0])
    assert lab == [0, 1, 1, None]


def test_rule_ops_keep_missing_for_not_equal() -> None:
    df = pd.DataFrame({"x": [1.0, 2.0, np.nan]})
    assert evaluate(df, {"column": "x", "op": "!=", "value": 1}).tolist() == [False, True, True]
    assert evaluate(df, {"column": "x", "op": ">=", "value": 2}).tolist() == [False, True, False]
    assert evaluate(df, {"column": "x", "op": "notna"}).tolist() == [True, True, False]
    assert evaluate(df, {"column": "x", "op": "in", "value": [2]}).tolist() == [False, True, False]
    with pytest.raises(RuleError):
        evaluate(df, {"column": "missing", "op": "notna"})
    with pytest.raises(RuleError):
        evaluate(df, {"column": "x", "op": "~"})
