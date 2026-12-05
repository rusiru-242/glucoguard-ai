import numpy as np
import pandas as pd
import pytest

from shared.data_processing.nhanes import (
    alcohol_past_year,
    apply_renames,
    apply_value_maps,
    clean_tiny_floats,
    derive_features,
    egfr_ckd_epi_2021,
    harmonise_blood_pressure,
    harmonise_cycle,
    legacy_age_at_diagnosis,
    ltpa_weekly,
    merge_components,
    on_medication,
    recode_special_codes,
    smoking_status,
)

TINY = 5.397605346934028e-79


def test_tiny_floats_become_zero() -> None:
    df = pd.DataFrame({"a": [TINY, 1.5, np.nan, -TINY]})
    out = clean_tiny_floats(df, 1e-30)
    assert out["a"].tolist()[:2] == [0.0, 1.5] and out["a"].iloc[3] == 0.0


def test_special_codes_are_per_variable(harm: dict) -> None:
    df = pd.DataFrame(
        {
            "DIQ010": [1.0, 2.0, 7.0, 9.0],
            "ALQ130": [7.0, 9.0, 777.0, 999.0],  # 7 / 9 drinks are real values here
            "PAD680": [600.0, 7777.0, 9999.0, 0.0],
            "ALQ121": [0.0, 10.0, 77.0, 99.0],
            "BMXWT": [77.0, 99.0, 7.0, 9.0],  # not listed: untouched
            "LEALPN": [-1.0, 0.0, 1.0, 3.0],
        }
    )
    out = recode_special_codes(df.copy(), harm)
    assert out["DIQ010"].tolist()[:2] == [1.0, 2.0] and out["DIQ010"].iloc[2:].isna().all()
    assert out["ALQ130"].tolist()[:2] == [7.0, 9.0] and out["ALQ130"].iloc[2:].isna().all()
    assert out["PAD680"].isna().tolist() == [False, True, True, False]
    assert out["ALQ121"].isna().tolist() == [False, False, True, True]
    assert out["BMXWT"].tolist() == [77.0, 99.0, 7.0, 9.0]
    assert out["LEALPN"].isna().tolist() == [True, False, False, False]


def test_value_map_less_than_one_year(harm: dict) -> None:
    out = apply_value_maps(pd.DataFrame({"DID040": [666.0, 45.0]}), harm)
    assert out["DID040"].tolist() == [0.0, 45.0]


def test_legacy_age_at_diagnosis(harm: dict) -> None:
    df = pd.DataFrame({"DID040G": [1.0, 2.0, 9.0, 1.0], "DID040Q": [52.0, np.nan, np.nan, 99999.0]})
    out = legacy_age_at_diagnosis(df, harm, "2003-2004")
    assert out["DID040"].iloc[0] == 52.0 and out["DID040"].iloc[1] == 0.0
    assert out["DID040"].iloc[2:].isna().all()
    untouched = legacy_age_at_diagnosis(pd.DataFrame({"DID040": [40.0]}), harm, "2017-2018")
    assert untouched["DID040"].tolist() == [40.0]


def test_rename_only_in_listed_cycles(harm: dict) -> None:
    old = apply_renames(pd.DataFrame({"LBXTR": [100.0]}), harm, "2011-2012")
    assert "LBXTLG" in old and "LBXTR" not in old
    new = apply_renames(pd.DataFrame({"LBXTLG": [90.0]}), harm, "2021-2023")
    assert list(new.columns) == ["LBXTLG"]


def test_blood_pressure_mean_and_method(harm: dict) -> None:
    df = pd.DataFrame(
        {
            "BPXSY1": [120.0, np.nan],
            "BPXSY2": [130.0, np.nan],
            "BPXSY3": [np.nan, np.nan],
            "BPXDI1": [0.0, np.nan],
            "BPXDI2": [80.0, np.nan],
            "BPXDI3": [70.0, np.nan],
        }
    )
    out = harmonise_blood_pressure(df, harm)
    assert out["sbp_mean"].iloc[0] == 125.0
    assert out["dbp_mean"].iloc[0] == 75.0  # diastolic 0 = not audible -> ignored
    assert out["bp_method"].iloc[0] == "auscultatory"
    assert pd.isna(out["bp_method"].iloc[1]) and np.isnan(out["sbp_mean"].iloc[1])
    osc = harmonise_blood_pressure(pd.DataFrame({"BPXOSY1": [140.0], "BPXODI1": [90.0]}), harm)
    assert osc["bp_method"].iloc[0] == "oscillometric" and osc["sbp_mean"].iloc[0] == 140.0


def test_bp_medication_old_and_new(harm: dict) -> None:
    rule = harm["questionnaire"]["on_bp_meds"]
    old = pd.DataFrame(
        {
            "BPQ020": [1.0, 1.0, 2.0, 1.0],
            "BPQ040A": [1.0, 2.0, np.nan, 1.0],
            "BPQ050A": [1.0, np.nan, np.nan, 2.0],
        }
    )
    assert on_medication(old, rule).tolist() == [1.0, 0.0, 0.0, 0.0]
    new = pd.DataFrame({"BPQ020": [1.0, 2.0, np.nan], "BPQ150": [1.0, np.nan, np.nan]})
    out = on_medication(new, rule)
    assert out.iloc[0] == 1.0 and out.iloc[1] == 0.0 and np.isnan(out.iloc[2])


def test_leisure_activity_old_and_new(harm: dict) -> None:
    rule = harm["questionnaire"]["ltpa_weekly"]
    old = pd.DataFrame({"PAQ650": [1.0, 2.0, 2.0, np.nan], "PAQ665": [2.0, 1.0, 2.0, np.nan]})
    out = ltpa_weekly(old, rule)
    assert out.iloc[:3].tolist() == [1.0, 1.0, 0.0] and np.isnan(out.iloc[3])
    new = pd.DataFrame(
        {
            "PAD790Q": [3.0, 0.0, 2.0, 0.0],
            "PAD790U": ["W", pd.NA, "M", pd.NA],
            "PAD810Q": [0.0, 0.0, 0.0, 60.0],
            "PAD810U": [pd.NA, pd.NA, pd.NA, "Y"],
        }
    )
    # 3/week -> active; none -> inactive; 2/month < 1/week -> inactive; 60/year > 1/week
    assert ltpa_weekly(new, rule).tolist() == [1.0, 0.0, 0.0, 1.0]


def test_alcohol_old_and_new(harm: dict) -> None:
    rule = harm["questionnaire"]["alcohol_past_year"]
    old = pd.DataFrame(
        {
            "ALQ120Q": [3.0, 0.0, np.nan, np.nan],
            "ALQ101": [1.0, 1.0, 2.0, 1.0],
            "ALQ110": [np.nan, np.nan, 2.0, np.nan],
        }
    )
    out = alcohol_past_year(old, rule)
    assert out.iloc[:3].tolist() == [1.0, 0.0, 0.0] and np.isnan(out.iloc[3])
    new = pd.DataFrame({"ALQ121": [5.0, 0.0, np.nan], "ALQ111": [1.0, 1.0, 2.0]})
    assert alcohol_past_year(new, rule).tolist() == [1.0, 0.0, 0.0]


def test_smoking_status(harm: dict) -> None:
    df = pd.DataFrame({"SMQ020": [2.0, 1.0, 1.0, 1.0], "SMQ040": [np.nan, 1.0, 3.0, np.nan]})
    out = smoking_status(df, harm["questionnaire"]["smoking_status"])
    assert out.iloc[:3].tolist() == ["never", "current", "former"] and pd.isna(out.iloc[3])


@pytest.mark.parametrize(
    ("scr", "age", "sex", "expected"),
    [
        (1.0, 60, 1, 86.2),  # male: 142 * (1/0.9)^-1.2 * 0.9938^60
        (0.7, 50, 2, 105.3),  # female at kappa: 142 * 0.9938^50 * 1.012
    ],
)
def test_egfr_ckd_epi_2021(harm: dict, scr: float, age: int, sex: int, expected: float) -> None:
    out = egfr_ckd_epi_2021(
        pd.Series([scr]), pd.Series([age]), pd.Series([sex]), harm["derived"]["egfr_ckd_epi_2021"]
    )
    assert out.iloc[0] == pytest.approx(expected, abs=0.1)


def test_hypertension_and_derived(harm: dict) -> None:
    df = pd.DataFrame(
        {
            "sbp_mean": [135.0, 120.0, 120.0, np.nan],
            "dbp_mean": [70.0, 75.0, 75.0, np.nan],
            "told_high_bp": [0.0, 0.0, 1.0, np.nan],
            "on_bp_meds": [0.0, 0.0, 0.0, np.nan],
            "BMXBMI": [18.5, 24.9, 30.0, np.nan],
            "RIDAGEYR": [20.0, 39.0, 60.0, 85.0],
            "BMXWAIST": [80.0, 90.0, 100.0, np.nan],
            "BMXHT": [160.0, 180.0, 200.0, 170.0],
            "LBXTC": [200.0, 180.0, np.nan, 150.0],
            "LBDHDD": [50.0, 60.0, 40.0, np.nan],
            "RIAGENDR": [1.0, 2.0, 1.0, 2.0],
            "LBXSCR": [1.0, 0.7, np.nan, 1.2],
            "DIQ010": [1.0, 2.0, 1.0, 2.0],
            "DID040": [10.0, np.nan, 70.0, np.nan],
            "DIQ050": [1.0, 2.0, 2.0, 2.0],
            "DIQ070": [1.0, np.nan, 2.0, np.nan],
        }
    )
    out = derive_features(df, harm)
    assert out["hypertension"].iloc[:3].tolist() == [1.0, 0.0, 1.0]
    assert np.isnan(out["hypertension"].iloc[3])
    assert out["bmi_category"].tolist()[:3] == ["normal", "normal", "obese"]
    assert out["age_group"].tolist() == ["20-39", "20-39", "60+", "60+"]
    assert out["waist_height_ratio"].iloc[0] == 0.5
    assert out["non_hdl"].iloc[0] == 150.0 and np.isnan(out["non_hdl"].iloc[2])
    assert out["diabetes_duration"].iloc[0] == 10.0
    assert out["diabetes_duration"].iloc[2] == 0.0  # clipped, not negative
    assert np.isnan(out["diabetes_duration"].iloc[1])  # not diagnosed -> missing
    assert out["diabetes_treatment"].iloc[0] == "insulin_and_pills"
    assert out["diabetes_treatment"].iloc[2] == "none"
    assert pd.isna(out["diabetes_treatment"].iloc[1])


def test_harmonise_cycle_end_to_end(harm: dict) -> None:
    raw = pd.DataFrame(
        {
            "SEQN": [1.0, 2.0],
            "cycle": ["2011-2012"] * 2,
            "RIAGENDR": [1.0, 2.0],
            "RIDAGEYR": [45.0, TINY],
            "DIQ010": [9.0, 2.0],
            "LBXTR": [150.0, np.nan],
            "RIDRETH3": [6.0, 3.0],
            "DMDEDUC2": [9.0, 5.0],
        }
    )
    out = harmonise_cycle(raw, harm, "2011-2012")
    assert out["RIDAGEYR"].iloc[1] == 0.0
    assert np.isnan(out["DIQ010"].iloc[0])
    assert "LBXTLG" in out and "LBXTR" not in out
    assert out["RIAGENDR"].tolist() == ["male", "female"]
    assert out["RIDRETH3"].tolist() == ["nh_asian", "nh_white"]
    assert pd.isna(out["DMDEDUC2"].iloc[0]) and out["DMDEDUC2"].iloc[1] == "college_grad"


def test_merge_rejects_unexpected_duplicate_columns() -> None:
    demo = pd.DataFrame({"SEQN": [1.0, 2.0], "RIDAGEYR": [30.0, 40.0]})
    glu = pd.DataFrame({"SEQN": [1.0], "WTSAF2YR": [5.0], "LBXGLU": [90.0]})
    trig = pd.DataFrame({"SEQN": [1.0], "WTSAF2YR": [5.0], "RIDAGEYR": [30.0]})
    merged = merge_components({"DEMO": demo, "GLU": glu}, "DEMO", "SEQN", ["WTSAF2YR"])
    assert len(merged) == 2 and np.isnan(merged["LBXGLU"].iloc[1])
    with pytest.raises(ValueError, match="repeats columns"):
        merge_components({"DEMO": demo, "GLU": glu, "TRIGLY": trig}, "DEMO", "SEQN", ["WTSAF2YR"])
