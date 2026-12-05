"""Module A / B / C builds on synthetic data: split integrity, labels and determinism."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from modules.complication_intelligence import common as module_b
from modules.early_detection.preprocessing import build as module_a
from modules.hospital_outcome.preprocessing import build as module_c
from shared.data_processing.features import FeatureSpec
from shared.data_processing.splits import SplitError, cycle_split
from tests.data_processing.conftest import synthetic_encounters, synthetic_nhanes


def _hashes(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = {}

    def walk(node: object, prefix: str = "") -> None:
        if isinstance(node, dict):
            if "sha256" in node:
                out[prefix] = node["sha256"]
            for k, v in node.items():
                walk(v, f"{prefix}/{k}")

    walk(data)
    return out


# ------------------------------------------------------------------------------- Module A
def test_module_a_test_set_is_only_held_out_cycle(
    tmp_path: Path, cfg_a: dict, nhanes_a: pd.DataFrame
) -> None:
    res = module_a.build(nhanes_a, cfg_a, tmp_path)
    assert set(res.splits["test"]["cycle"]) == {"2021-2023"}
    for name in ("train", "val"):
        assert "2021-2023" not in set(res.splits[name]["cycle"])
    for name, df in res.splits.items():
        assert df["elevated_risk"].notna().all(), name
        assert (df["elevated_risk"] == (df["LBXGH"] >= 5.7).astype("Int8")).all(), name
        fasting = df["LBXGLU"].notna()
        for lab in ("elevated_risk_fpg", "undiagnosed_diabetes_fpg"):
            assert df.loc[~fasting, lab].isna().all() and df.loc[fasting, lab].notna().all()
        assert (df["RIDAGEYR"] >= 20).all()
        assert "DIQ010" not in df.columns  # diagnosis question is never stored in Module A
        spec = FeatureSpec.from_config(cfg_a)
        assert spec.forbidden_in([c for c in df.columns if c in spec.all]) == []
    # design columns kept for weighted evaluation
    assert {"SEQN", "cycle", "SDMVPSU", "SDMVSTRA", "WTMEC2YR", "WTSAF2YR"} <= set(
        res.splits["train"].columns
    )
    manifest = json.loads((tmp_path / cfg_a["output"]["splits_manifest"]).read_text("utf-8"))
    assert manifest["splits"]["test"]["cycles"] == ["2021-2023"]
    assert (tmp_path / cfg_a["output"]["cohort_report"]).is_file()
    assert "Variables dropped and why" in (tmp_path / cfg_a["output"]["quality_report"]).read_text(
        "utf-8"
    )


def test_module_a_cohort_excludes_diagnosed_and_treated(
    tmp_path: Path, cfg_a: dict, nhanes_a: pd.DataFrame
) -> None:
    cohort, flow = module_a.build_cohort(nhanes_a, cfg_a)
    assert (cohort["RIDAGEYR"] >= 20).all()
    assert not (cohort["DIQ010"] == 1).any() and cohort["DIQ010"].notna().all()
    assert not (cohort["DIQ050"] == 1).any() and not (cohort["DIQ070"] == 1).any()
    assert not (cohort["RIDEXPRG"] == 1).any() and cohort["LBXGH"].notna().all()
    assert flow.steps[0].n_in == len(nhanes_a) and flow.n_final == len(cohort)
    assert sum(s.excluded for s in flow.steps) == len(nhanes_a) - len(cohort)


def test_module_a_build_is_deterministic(
    tmp_path: Path, cfg_a: dict, nhanes_a: pd.DataFrame
) -> None:
    module_a.build(nhanes_a, cfg_a, tmp_path / "one")
    module_a.build(nhanes_a, cfg_a, tmp_path / "two")
    p = cfg_a["output"]["splits_manifest"]
    h1, h2 = _hashes(tmp_path / "one" / p), _hashes(tmp_path / "two" / p)
    assert h1 and h1 == h2
    other = module_a.build(nhanes_a, {**cfg_a, "seed": 7}, tmp_path / "three")
    assert other.manifest["splits"]["train"]["sha256"] != h1["/splits/train"]


def test_module_a_feature_missing_in_a_cycle_is_dropped(
    tmp_path: Path, cfg_a: dict, nhanes_a: pd.DataFrame
) -> None:
    df = nhanes_a.copy()
    df.loc[df["cycle"] == "2021-2023", "PAD680"] = np.nan
    res = module_a.build(df, cfg_a, tmp_path)
    assert "PAD680" in res.manifest["dropped_features"]
    assert "PAD680" not in res.manifest["features"]["numeric"]


def test_pima_check_has_overlap_features_only(cfg_a: dict) -> None:
    pima = pd.DataFrame(
        {
            "Age": [30, 50],
            "BMI": [0.0, 31.2],
            "BloodPressure": [70, 0],
            "Glucose": [140, 90],
            "Outcome": [1, 0],
        }
    )
    out = module_a.build_pima(pima, cfg_a)
    assert list(out.columns) == ["RIDAGEYR", "BMXBMI", "dbp_mean", "Outcome"]
    assert np.isnan(out["BMXBMI"].iloc[0]) and np.isnan(out["dbp_mean"].iloc[1])


def test_cycle_split_rejects_overlapping_cycles() -> None:
    df = pd.DataFrame({"cycle": ["a", "b"], "y": [0, 1]})
    with pytest.raises(SplitError):
        cycle_split(df, ["a", "b"], ["b"], 0.5, "y", 0)


# ------------------------------------------------------------------------------- Module B
def _nhanes_b(cfg_b: dict, cycles: list[str], seed: int) -> pd.DataFrame:
    feats: set[str] = set()
    cats: set[str] = set()
    for name in cfg_b["complications"]:
        f = cfg_b["complications"][name]["features"]
        feats |= set(f["numeric"])
        cats |= set(f["categorical"])
    return synthetic_nhanes(
        cycles, 700, seed=seed, numeric=sorted(feats - {"cvd_history"}), categorical=sorted(cats)
    )


def test_module_b_cycle_split_and_label_inputs(tmp_path: Path, cfg_b: dict) -> None:
    df = _nhanes_b(cfg_b, ["2011-2012", "2013-2014", "2015-2016", "2017-2018"], seed=3)
    for name in ("kidney", "cardiovascular", "eye"):
        res = module_b.build_complication(name, df, cfg_b, tmp_path)
        assert set(res.splits["test"]["cycle"]) == {"2017-2018"}, name
        assert "2017-2018" not in set(pd.concat([res.splits["train"], res.splits["val"]])["cycle"])
        assert res.features.forbidden_in(res.features.all) == []
        assert (tmp_path / cfg_b["output"]["processed_dir"] / name / "test.parquet").is_file()
    kid = module_b.build_complication("kidney", df, cfg_b, tmp_path)
    assert "URDACT" in kid.table.columns  # audit column kept...
    assert "URDACT" not in kid.features.all  # ...but never a feature


def test_module_b_survival_join(tmp_path: Path, cfg_b: dict) -> None:
    df = _nhanes_b(cfg_b, ["2011-2012", "2013-2014", "2015-2016", "2017-2018"], seed=4)
    rng = np.random.default_rng(0)
    lmf = pd.DataFrame(
        {
            "SEQN": df["SEQN"],
            "cycle": df["cycle"],
            "ELIGSTAT": rng.choice([1, 2, 3], len(df), p=[0.9, 0.05, 0.05]),
            "MORTSTAT": rng.choice([0, 1], len(df), p=[0.8, 0.2]),
            "UCOD_LEADING": rng.choice([1, 2, 5, 10], len(df)),
            "PERMTH_EXM": rng.integers(1, 100, len(df)),
            "PERMTH_INT": rng.integers(1, 100, len(df)),
        }
    )
    res = module_b.build_complication("cardiovascular_survival", df, cfg_b, tmp_path, lmf=lmf)
    t = res.table.merge(lmf, on=["SEQN", "cycle"], suffixes=("", "_lmf"))
    assert (t["ELIGSTAT"] == 1).all()
    expected = ((t["MORTSTAT"] == 1) & t["UCOD_LEADING"].isin([1, 5])).astype(int)
    assert (t["cv_death"].astype(int) == expected).all()
    assert (t["followup_months"] == t["PERMTH_EXM"]).all()
    assert "cvd_history" in res.features.all
    manifest = module_b.build_all([res], cfg_b, tmp_path)
    assert manifest["complications"]["cardiovascular_survival"]["status"] == "exploratory"
    report = (tmp_path / cfg_b["output"]["quality_report"]).read_text(encoding="utf-8")
    assert "## cardiovascular_survival (EXPLORATORY)" in report
    assert "> **Exploratory:**" in report


def test_module_b_neuropathy_stratified_three_way(tmp_path: Path, cfg_b: dict) -> None:
    df = _nhanes_b(cfg_b, ["1999-2000", "2001-2002", "2003-2004"], seed=5)
    res = module_b.build_complication("neuropathy", df, cfg_b, tmp_path)
    sizes = {k: len(v) for k, v in res.splits.items()}
    total = sum(sizes.values())
    assert sizes["test"] == pytest.approx(0.2 * total, abs=2)
    prev = {k: v["peripheral_neuropathy"].mean() for k, v in res.splits.items()}
    assert max(prev.values()) - min(prev.values()) < 0.03
    manifest = module_b.build_all([res], cfg_b, tmp_path)
    assert manifest["complications"]["neuropathy"]["split"] == "stratified"


# ------------------------------------------------------------------------------- Module C
def test_module_c_no_patient_overlap_and_exclusions(
    tmp_path: Path, cfg_c: dict, ids_text: str
) -> None:
    raw = synthetic_encounters(600, seed=2)
    res = module_c.build(raw, ids_text, cfg_c, tmp_path)
    pats = {k: set(v["patient_nbr"]) for k, v in res.splits.items()}
    assert not (pats["train"] & pats["val"]) and not (pats["train"] & pats["test"])
    assert not (pats["val"] & pats["test"])
    excluded = set(cfg_c["exclude_discharge"]["ids"])
    assert not res.table["discharge_disposition"].str.contains("Expired|Hospice").any()
    assert len(res.table) == int((~raw["discharge_disposition_id"].isin(excluded)).sum())
    t = res.table
    assert set(t["readmit_30d"].unique()) <= {0, 1}
    assert ((t["readmitted"] == "<30") == (t["readmit_30d"] == 1)).all()
    assert "weight" not in t.columns
    assert (t["payer_code"].isna()).sum() == 0 and "Missing" in set(t["payer_code"])


def test_module_c_feature_engineering(cfg_c: dict, ids_text: str) -> None:
    raw = pd.DataFrame(synthetic_encounters(5, seed=9).iloc[:1]).reset_index(drop=True)
    raw.loc[0, ["age", "diag_1", "diag_2", "diag_3", "metformin", "insulin"]] = [
        "[70-80)",
        "250.83",
        "V57",
        "786",
        "Up",
        "Down",
    ]
    for med in cfg_c["medications"]:
        if med not in ("metformin", "insulin"):
            raw.loc[0, med] = "No"
    ids = module_c.parse_ids_mapping(
        (Path(__file__).resolve().parents[1] / "fixtures" / "ids_mapping_module_c.csv").read_text(
            encoding="utf-8"
        )
    )
    out = module_c.engineer(raw, ids, cfg_c)
    row = out.iloc[0]
    assert row["age_ordinal"] == 7
    assert (row["diag_1_group"], row["diag_2_group"], row["diag_3_group"]) == (
        "diabetes",
        "other",
        "respiratory",
    )
    assert (row["n_meds_used"], row["n_meds_up"], row["n_meds_down"], row["n_meds_changed"]) == (
        2,
        1,
        1,
        2,
    )
    assert (
        row["total_prior_visits"]
        == raw.loc[0, ["number_outpatient", "number_emergency", "number_inpatient"]].sum()
    )


@pytest.mark.parametrize(
    ("code", "group"),
    [
        ("428", "circulatory"),
        ("785", "circulatory"),
        ("459.9", "circulatory"),
        ("460", "respiratory"),
        ("250", "diabetes"),
        ("250.02", "diabetes"),
        ("996.81", "injury"),
        ("715", "musculoskeletal"),
        ("599", "genitourinary"),
        ("174", "neoplasms"),
        ("V45", "other"),
        ("E909", "other"),
        ("276", "other"),
        (None, None),
    ],
)
def test_icd9_grouping(cfg_c: dict, code: str | None, group: str | None) -> None:
    assert module_c.icd9_group(code, cfg_c["icd9_groups"], "other") == group


def test_module_c_exclusion_ids_validated_against_mapping(cfg_c: dict, ids_text: str) -> None:
    ids = module_c.parse_ids_mapping(ids_text)
    assert len(module_c.validate_exclusions(ids, cfg_c)) == 6
    bad = {**cfg_c, "exclude_discharge": {**cfg_c["exclude_discharge"], "ids": [1, 11]}}
    with pytest.raises(module_c.DataValidationError, match="discharge_disposition_id 1"):
        module_c.validate_exclusions(ids, bad)


def test_module_c_first_encounter_only(tmp_path: Path, cfg_c: dict, ids_text: str) -> None:
    raw = synthetic_encounters(300, seed=6)
    res = module_c.build(raw, ids_text, {**cfg_c, "first_encounter_only": True}, tmp_path)
    assert res.table["patient_nbr"].is_unique


def test_module_c_build_is_deterministic(tmp_path: Path, cfg_c: dict, ids_text: str) -> None:
    raw = synthetic_encounters(400, seed=8)
    module_c.build(raw, ids_text, cfg_c, tmp_path / "one")
    module_c.build(raw, ids_text, cfg_c, tmp_path / "two")
    p = cfg_c["output"]["splits_manifest"]
    assert _hashes(tmp_path / "one" / p) == _hashes(tmp_path / "two" / p)
