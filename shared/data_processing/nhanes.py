"""Load, merge and harmonise NHANES cycles (configs/nhanes_harmonisation.yaml).

Pipeline per cycle: read every component XPT -> left-join on DEMO by SEQN -> add ``cycle`` ->
clean tiny floats -> recode special codes -> value maps -> renames -> blood pressure ->
redesigned questions -> derived features -> readable categorical labels.

Nothing here imputes, scales or encodes: stored values stay raw, missing stays missing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from shared.data_acquisition.readers import lmf_specs_for
from shared.data_acquisition.specs import lmf_program_spec, lmf_specs, nhanes_specs
from shared.utilities.config import load_config
from shared.utilities.lmf import read_lmf
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

HARMONISATION_CONFIG = "nhanes_harmonisation.yaml"


def load_harmonisation(path: Path | str | None = None) -> dict[str, Any]:
    return load_config(path if path is not None else HARMONISATION_CONFIG)


# ---------------------------------------------------------------------------------------------
# Reading and merging
# ---------------------------------------------------------------------------------------------
def clean_tiny_floats(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Set |x| < threshold (pandas' XPT representation of 0, ~5.4e-79) to exactly 0."""
    num = df.select_dtypes(include="number").columns
    for col in num:
        s = df[col]
        tiny = s.notna() & (s.abs() < threshold) & (s != 0)
        if tiny.any():
            df.loc[tiny, col] = 0.0
    return df


def read_xpt(path: Path, threshold: float = 1e-30) -> pd.DataFrame:
    df = pd.read_sas(path, format="xport", encoding="latin-1")
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].astype("string").str.strip().replace("", pd.NA)
    return clean_tiny_floats(df, threshold)


def merge_components(
    frames: dict[str, pd.DataFrame], base: str, id_col: str, shared: list[str]
) -> pd.DataFrame:
    """Left-join every component onto ``base`` by ``id_col``; drop duplicated columns."""
    if base not in frames:
        raise KeyError(f"base component {base} missing")
    merged = frames[base].copy()
    if merged[id_col].duplicated().any():
        raise ValueError(f"duplicate {id_col} in {base}")
    for name, frame in frames.items():
        if name == base:
            continue
        if frame[id_col].duplicated().any():
            raise ValueError(f"duplicate {id_col} in {name}")
        dup = [c for c in frame.columns if c != id_col and c in merged.columns]
        unexpected = [c for c in dup if c not in shared]
        if unexpected:
            raise ValueError(f"{name} repeats columns {unexpected}; add to shared_columns?")
        merged = merged.merge(frame.drop(columns=dup), on=id_col, how="left", validate="1:1")
    return merged


def load_cycle(
    datasets_cfg: dict[str, Any], harm: dict[str, Any], set_name: str, cycle: str, root: Path
) -> pd.DataFrame:
    """Read and merge all component files of one cycle (raw values, no harmonisation)."""
    specs = [s for s in nhanes_specs(datasets_cfg, set_name) if s.cycle == cycle]
    if not specs:
        raise KeyError(f"no files configured for {set_name} {cycle}")
    thr = float(harm.get("tiny_float_threshold", 1e-30))
    frames = {}
    for spec in specs:
        path = spec.abs_path(root)
        if not path.is_file():
            raise FileNotFoundError(f"{path} missing; run python scripts/download_all.py")
        frames[str(spec.component)] = read_xpt(path, thr)
    merged = merge_components(
        frames, harm["base_component"], harm["id_column"], list(harm.get("shared_columns", []))
    )
    merged.insert(1, "cycle", cycle)
    log.info(
        "NHANES %s %s: %s participants, %d columns (%d files)",
        set_name,
        cycle,
        f"{len(merged):,}",
        merged.shape[1],
        len(specs),
    )
    return merged


def load_lmf(datasets_cfg: dict[str, Any], set_name: str, root: Path) -> pd.DataFrame:
    """All linked-mortality records of an LMF set, with a ``cycle`` column."""
    col_specs = lmf_specs_for(root, lmf_program_spec(datasets_cfg))
    if col_specs is None:
        raise FileNotFoundError("LMF R read-in program missing; run scripts/download_all.py")
    parts = []
    for spec in lmf_specs(datasets_cfg, set_name):
        if not spec.path.endswith(".dat"):
            continue
        df = read_lmf(spec.abs_path(root), col_specs)
        df["cycle"] = spec.cycle
        parts.append(df)
    out = pd.concat(parts, ignore_index=True)
    out["SEQN"] = out["SEQN"].astype(float)
    return out


# ---------------------------------------------------------------------------------------------
# Recoding
# ---------------------------------------------------------------------------------------------
def recode_special_codes(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    """Refused / don't know codes -> NaN, per variable as listed in config."""
    for group in harm.get("special_codes", []):
        codes = [float(c) for c in group["codes"]]
        for var in group["variables"]:
            if var in df.columns:
                num = pd.to_numeric(df[var], errors="coerce")
                df[var] = num.where(~num.isin(codes))
    return df


def apply_value_maps(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    for var, mapping in (harm.get("value_maps") or {}).items():
        if var in df.columns:
            df[var] = df[var].replace({float(k): float(v) for k, v in mapping.items()})
    return df


def apply_renames(df: pd.DataFrame, harm: dict[str, Any], cycle: str) -> pd.DataFrame:
    for r in harm.get("renames", []):
        if cycle in r.get("cycles", []) and r["from"] in df.columns:
            if r["to"] in df.columns:
                raise ValueError(f"{cycle}: both {r['from']} and {r['to']} present")
            df = df.rename(columns={r["from"]: r["to"]})
    return df


def legacy_age_at_diagnosis(df: pd.DataFrame, harm: dict[str, Any], cycle: str) -> pd.DataFrame:
    """Build DID040 (age at diagnosis, years) from the 1999-2004 unit + quantity pair."""
    spec = harm.get("legacy_age_at_diagnosis")
    if not spec:
        return df
    for src in spec["sources"]:
        if cycle not in src["cycles"] or src["unit"] not in df.columns:
            continue
        unit, qty = _col(df, src["unit"]), _col(df, src["quantity"])
        qty = qty.where(~qty.isin([float(x) for x in spec["quantity_missing"]]))
        age = pd.Series(np.nan, index=df.index)
        age[unit == spec["unit_years"]] = qty[unit == spec["unit_years"]]
        age[unit == spec["unit_less_than_one_year"]] = 0.0
        df[spec["target"]] = age
    return df


# ---------------------------------------------------------------------------------------------
# Blood pressure
# ---------------------------------------------------------------------------------------------
def harmonise_blood_pressure(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    """Mean systolic / diastolic of available readings; ``bp_method`` per participant."""
    df["sbp_mean"] = np.nan
    df["dbp_mean"] = np.nan
    df["bp_method"] = pd.Series(pd.NA, index=df.index, dtype="string")
    for method, spec in harm["blood_pressure"].items():
        sys_cols = [c for c in spec["systolic"] if c in df.columns]
        dia_cols = [c for c in spec["diastolic"] if c in df.columns]
        if not sys_cols and not dia_cols:
            continue
        sys_v = df[sys_cols].apply(pd.to_numeric, errors="coerce")
        dia_v = df[dia_cols].apply(pd.to_numeric, errors="coerce")
        if spec.get("zero_is_missing"):
            sys_v = sys_v.where(sys_v > 0)
            dia_v = dia_v.where(dia_v > 0)
        sbp, dbp = sys_v.mean(axis=1), dia_v.mean(axis=1)
        has = sbp.notna() | dbp.notna()
        fill = has & df["sbp_mean"].isna() & df["dbp_mean"].isna()
        df.loc[fill, "sbp_mean"] = sbp[fill]
        df.loc[fill, "dbp_mean"] = dbp[fill]
        df.loc[fill, "bp_method"] = method
    return df


# ---------------------------------------------------------------------------------------------
# Redesigned questionnaire items
# ---------------------------------------------------------------------------------------------
def _col(df: pd.DataFrame, name: str) -> pd.Series:
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce")
    return pd.Series(np.nan, index=df.index)


def _yes_no(s: pd.Series) -> pd.Series:
    """1 -> 1.0, 2 -> 0.0, anything else -> NaN."""
    return s.map({1.0: 1.0, 2.0: 0.0})


def _has(df: pd.DataFrame, *cols: str) -> bool:
    return any(c in df.columns for c in cols)


def on_medication(df: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    """Harmonised "currently taking prescribed medication" (1/0/NaN)."""
    out = pd.Series(np.nan, index=df.index)
    told = _col(df, rule["told"])
    if _has(df, rule["new"]["taking"]):
        out = _yes_no(_col(df, rule["new"]["taking"]))
    elif _has(df, rule["old"]["taking"], rule["old"]["prescribed"]):
        out = _yes_no(_col(df, rule["old"]["taking"]))
        out[_col(df, rule["old"]["prescribed"]) == 2] = 0.0
    out[(told == 2) & out.isna()] = 0.0  # never told -> not asked -> not on medication
    return out


def ltpa_weekly(df: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    """Any moderate/vigorous leisure-time activity in a typical week (1/0/NaN)."""
    if _has(df, *rule["new"]["moderate"][:1], *rule["new"]["vigorous"][:1]):
        per_week = {k: float(v) for k, v in rule["per_week"].items()}
        weekly = []
        for q_col, u_col in (rule["new"]["moderate"], rule["new"]["vigorous"]):
            q = _col(df, q_col)
            unit = df[u_col].astype("string") if u_col in df.columns else None
            factor = unit.map(per_week).astype(float) if unit is not None else np.nan
            w = q * factor
            w[q == 0] = 0.0  # "0" frequency is recorded without a unit
            weekly.append(w)
        mod, vig = weekly
        out = pd.Series(np.nan, index=df.index)
        out[(mod >= 1) | (vig >= 1)] = 1.0
        out[(mod < 1) & (vig < 1)] = 0.0
        return out
    if _has(df, rule["old"]["vigorous"], rule["old"]["moderate"]):
        vig = _col(df, rule["old"]["vigorous"])
        mod = _col(df, rule["old"]["moderate"])
        out = pd.Series(np.nan, index=df.index)
        out[(vig == 1) | (mod == 1)] = 1.0
        out[(vig == 2) & (mod == 2)] = 0.0
        return out
    return pd.Series(np.nan, index=df.index)


def alcohol_past_year(df: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    """Drank any alcohol in the past 12 months (1/0/NaN)."""
    out = pd.Series(np.nan, index=df.index)
    if _has(df, rule["new"]["frequency"], rule["new"]["ever"]):
        freq = _col(df, rule["new"]["frequency"])
        out[freq.between(1, 10)] = 1.0
        out[freq == 0] = 0.0
        out[(_col(df, rule["new"]["ever"]) == 2) & out.isna()] = 0.0
    elif _has(df, rule["old"]["frequency"], rule["old"]["twelve_per_year"]):
        freq = _col(df, rule["old"]["frequency"])
        out[freq > 0] = 1.0
        out[freq == 0] = 0.0
        never = (_col(df, rule["old"]["twelve_per_year"]) == 2) & (
            _col(df, rule["old"]["twelve_lifetime"]) == 2
        )
        out[never & out.isna()] = 0.0
    return out


def smoking_status(df: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    ever, now = _col(df, rule["ever100"]), _col(df, rule["now"])
    out = pd.Series(pd.NA, index=df.index, dtype="string")
    out[ever == 2] = "never"
    out[(ever == 1) & now.isin([1.0, 2.0])] = "current"
    out[(ever == 1) & (now == 3)] = "former"
    return out


def harmonise_questionnaire(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    q = harm["questionnaire"]
    df["told_high_bp"] = _yes_no(_col(df, q["told_high_bp"]["source"]))
    df["told_high_chol"] = _yes_no(_col(df, q["told_high_chol"]["source"]))
    df["on_bp_meds"] = on_medication(df, q["on_bp_meds"])
    df["on_chol_meds"] = on_medication(df, q["on_chol_meds"])
    df["ltpa_weekly"] = ltpa_weekly(df, q["ltpa_weekly"])
    df["alcohol_past_year"] = alcohol_past_year(df, q["alcohol_past_year"])
    drinks = _col(df, q["drinks_per_day"]["source"])
    df["drinks_per_day"] = drinks.where(df["alcohol_past_year"] == 1)
    df.loc[df["alcohol_past_year"] == 0, "drinks_per_day"] = 0.0
    df["smoking_status"] = smoking_status(df, q["smoking_status"])
    return df


# ---------------------------------------------------------------------------------------------
# Derived features
# ---------------------------------------------------------------------------------------------
def _binned(s: pd.Series, spec: dict[str, Any]) -> pd.Series:
    cats = pd.cut(
        pd.to_numeric(s, errors="coerce"),
        bins=[float(b) for b in spec["bins"]],
        labels=list(spec["labels"]),
        right=False,
    )
    return cats.astype("string")


def egfr_ckd_epi_2021(
    creatinine: pd.Series, age: pd.Series, sex: pd.Series, spec: dict[str, Any]
) -> pd.Series:
    """Race-free CKD-EPI 2021 eGFR (mL/min/1.73 m^2) from serum creatinine in mg/dL."""
    female = pd.to_numeric(sex, errors="coerce") == float(spec["female_code"])
    kappa = np.where(female, spec["kappa"]["female"], spec["kappa"]["male"])
    alpha = np.where(female, spec["alpha"]["female"], spec["alpha"]["male"])
    ratio = pd.to_numeric(creatinine, errors="coerce").to_numpy(dtype=float) / kappa
    with np.errstate(invalid="ignore", divide="ignore"):
        egfr = (
            float(spec["constant"])
            * np.minimum(ratio, 1.0) ** alpha
            * np.maximum(ratio, 1.0) ** float(spec["exponent_above"])
            * float(spec["age_base"]) ** pd.to_numeric(age, errors="coerce").to_numpy(float)
            * np.where(female, float(spec["female_factor"]), 1.0)
        )
    out = pd.Series(egfr, index=creatinine.index)
    return out.where(np.isfinite(out) & (pd.to_numeric(creatinine, errors="coerce") > 0))


def derive_features(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    d = harm["derived"]
    df["bmi_category"] = _binned(_col(df, d["bmi_category"]["source"]), d["bmi_category"])
    df["age_group"] = _binned(_col(df, d["age_group"]["source"]), d["age_group"])
    df["waist_height_ratio"] = _col(df, "BMXWAIST") / _col(df, "BMXHT")
    df["non_hdl"] = _col(df, "LBXTC") - _col(df, "LBDHDD")

    h = d["hypertension"]
    measured_high = (df["sbp_mean"] >= h["sbp_min"]) | (df["dbp_mean"] >= h["dbp_min"])
    measured_known = df["sbp_mean"].notna() & df["dbp_mean"].notna()
    any_yes = measured_high | (df["told_high_bp"] == 1) | (df["on_bp_meds"] == 1)
    all_no = measured_known & ~measured_high & (df["told_high_bp"] == 0)
    df["hypertension"] = np.nan
    df.loc[all_no, "hypertension"] = 0.0
    df.loc[any_yes, "hypertension"] = 1.0

    e = d["egfr_ckd_epi_2021"]
    df["egfr_ckd_epi_2021"] = egfr_ckd_epi_2021(
        _col(df, e["creatinine"]), _col(df, "RIDAGEYR"), _col(df, "RIAGENDR"), e
    )

    # Diabetes duration / treatment: only meaningful for diagnosed participants (Module B).
    diagnosed = _col(df, "DIQ010") == 1
    duration = (_col(df, "RIDAGEYR") - _col(df, "DID040")).clip(lower=0)
    df["diabetes_duration"] = duration.where(diagnosed)
    insulin, pills = _col(df, "DIQ050"), _col(df, "DIQ070")
    treat = pd.Series(pd.NA, index=df.index, dtype="string")
    treat[(insulin == 2) & (pills == 2)] = "none"
    treat[(insulin == 2) & (pills == 1)] = "pills_only"
    treat[(insulin == 1) & (pills == 2)] = "insulin_only"
    treat[(insulin == 1) & (pills == 1)] = "insulin_and_pills"
    treat[(insulin == 1) & pills.isna()] = "insulin_only"
    df["diabetes_treatment"] = treat.where(diagnosed)
    return df


def label_categoricals(df: pd.DataFrame, harm: dict[str, Any]) -> pd.DataFrame:
    """Replace numeric category codes with readable strings (missing stays missing)."""
    for var, mapping in (harm.get("categorical_labels") or {}).items():
        if var in df.columns:
            codes = pd.to_numeric(df[var], errors="coerce")
            df[var] = codes.map({float(k): str(v) for k, v in mapping.items()}).astype("string")
    return df


def harmonise_cycle(df: pd.DataFrame, harm: dict[str, Any], cycle: str) -> pd.DataFrame:
    """Apply every harmonisation step to one merged cycle."""
    df = df.copy()
    df = clean_tiny_floats(df, float(harm.get("tiny_float_threshold", 1e-30)))
    df = recode_special_codes(df, harm)
    df = apply_value_maps(df, harm)
    df = apply_renames(df, harm, cycle)
    df = legacy_age_at_diagnosis(df, harm, cycle)
    df = harmonise_blood_pressure(df, harm)
    df = harmonise_questionnaire(df, harm)
    df = derive_features(df, harm)
    return label_categoricals(df, harm)


def build_nhanes_table(
    datasets_cfg: dict[str, Any],
    harm: dict[str, Any],
    set_name: str,
    cycles: list[str],
    root: Path,
) -> pd.DataFrame:
    """Harmonised, stacked table for ``cycles`` of one NHANES set."""
    parts = [
        harmonise_cycle(load_cycle(datasets_cfg, harm, set_name, c, root), harm, c) for c in cycles
    ]
    out = pd.concat(parts, ignore_index=True, sort=False)
    log.info("NHANES %s harmonised: %s rows x %d columns", set_name, f"{len(out):,}", out.shape[1])
    return out
