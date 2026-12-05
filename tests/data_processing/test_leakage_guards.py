"""Forbidden inputs never appear in feature lists, matrices or written manifests."""

import json

import numpy as np
import pandas as pd
import pytest

from modules.complication_intelligence.common import complication_config
from shared.data_processing.features import FeatureSpec, LeakageError, make_feature_matrix
from shared.data_processing.pipelines import build_preprocessor
from shared.utilities.paths import get_project_root


def _all_module_configs(cfg_a: dict, cfg_b: dict, cfg_c: dict) -> dict[str, dict]:
    cfgs = {"A": cfg_a, "C": cfg_c}
    for name in cfg_b["complications"]:
        cfgs[f"B/{name}"] = complication_config(cfg_b, name)
    return cfgs


def test_configured_features_are_never_forbidden(cfg_a: dict, cfg_b: dict, cfg_c: dict) -> None:
    for name, cfg in _all_module_configs(cfg_a, cfg_b, cfg_c).items():
        spec = FeatureSpec.from_config(cfg)
        assert spec.forbidden_in(spec.all) == [], name
        spec.check()


@pytest.mark.parametrize(
    "column",
    [
        "LBXGH",
        "LBXGLU",
        "LBXSGL",
        "LBXIN",
        "DIQ010",
        "DIQ160",
        "DID040",
        "diabetes_duration",
        "diabetes_treatment",
        "elevated_risk",
        "undiagnosed_diabetes",
        "elevated_risk_fpg",
        "undiagnosed_diabetes_fpg",
        "elevated_risk_criterion",
        "LBXTLG",
        "LBDLDL",
        "egfr_ckd_epi_2021",
        "SEQN",
        "cycle",
        "WTMEC2YR",
        "SDMVPSU",
        "glucose_any",
        "hba1c_cat",
    ],
)
def test_module_a_forbids_label_inputs(cfg_a: dict, column: str) -> None:
    spec = FeatureSpec.from_config(cfg_a)
    assert spec.forbidden_in([column]) == [column]


@pytest.mark.parametrize(
    ("complication", "columns"),
    [
        (
            "kidney",
            [
                "URDACT",
                "URXUMA",
                "URXUCR",
                "LBXSCR",
                "egfr_ckd_epi_2021",
                "KIQ022",
                "kidney_disease",
            ],
        ),
        ("cardiovascular", ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F", "cvd_any"]),
        (
            "cardiovascular_survival",
            ["MORTSTAT", "UCOD_LEADING", "PERMTH_EXM", "cv_death", "followup_months"],
        ),
        ("eye", ["DIQ080", "retinopathy", "VIQ200"]),
        ("neuropathy", ["LEALPN", "LEARPN", "LEXLMH11", "LEDSCCT1", "peripheral_neuropathy"]),
    ],
)
def test_module_b_forbids_own_label_inputs(
    cfg_b: dict, complication: str, columns: list[str]
) -> None:
    spec = FeatureSpec.from_config(complication_config(cfg_b, complication))
    assert spec.forbidden_in(columns) == columns


def test_module_b_allows_hba1c_and_duration(cfg_b: dict) -> None:
    spec = FeatureSpec.from_config(complication_config(cfg_b, "kidney"))
    assert {"LBXGH", "diabetes_duration"} <= set(spec.all)
    assert "diabetes_treatment" in spec.categorical


def test_module_c_forbids_ids_and_label(cfg_c: dict) -> None:
    spec = FeatureSpec.from_config(cfg_c)
    cols = ["readmitted", "readmit_30d", "encounter_id", "patient_nbr", "weight"]
    assert spec.forbidden_in(cols) == cols


def test_forbidden_feature_in_config_raises(cfg_a: dict) -> None:
    bad = {**cfg_a, "features": {"numeric": ["RIDAGEYR", "LBXGH"], "categorical": []}}
    with pytest.raises(LeakageError, match="LBXGH"):
        build_preprocessor(bad)
    df = pd.DataFrame({"RIDAGEYR": [40.0], "LBXGH": [5.5]})
    with pytest.raises(LeakageError):
        make_feature_matrix(df, FeatureSpec.from_config(bad))


def test_forbidden_column_in_matrix_raises(cfg_a: dict) -> None:
    spec = FeatureSpec.from_config(cfg_a)
    with pytest.raises(LeakageError, match="DIQ010"):
        spec.check(["RIDAGEYR", "DIQ010"])


def test_feature_matrix_selects_only_features(cfg_a: dict) -> None:
    spec = FeatureSpec(["x"], ["c"], ["LBXGH"], [])
    df = pd.DataFrame({"x": [1.0], "c": ["a"], "LBXGH": [6.0], "SEQN": [1.0]})
    assert list(make_feature_matrix(df, spec).columns) == ["x", "c"]
    with pytest.raises(KeyError):
        make_feature_matrix(df.drop(columns="x"), spec)


def test_committed_manifests_have_no_forbidden_features(
    cfg_a: dict, cfg_b: dict, cfg_c: dict
) -> None:
    root = get_project_root()
    checked = 0
    for cfg, path in [
        (cfg_a, "datasets/early_detection/SPLITS.json"),
        (cfg_c, "datasets/readmission/SPLITS.json"),
    ]:
        if (root / path).is_file():
            feats = json.loads((root / path).read_text(encoding="utf-8"))["features"]
            assert (
                FeatureSpec.from_config(cfg).forbidden_in(feats["numeric"] + feats["categorical"])
                == []
            )
            checked += 1
    b = root / "datasets/complications/SPLITS.json"
    if b.is_file():
        for name, entry in json.loads(b.read_text(encoding="utf-8"))["complications"].items():
            spec = FeatureSpec.from_config(complication_config(cfg_b, name))
            assert (
                spec.forbidden_in(entry["features"]["numeric"] + entry["features"]["categorical"])
                == []
            ), name
            checked += 1
    if not checked:
        pytest.skip("no SPLITS.json manifests yet")
    assert np.isfinite(checked)
