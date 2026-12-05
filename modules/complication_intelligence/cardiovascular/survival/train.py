"""Train the EXPLORATORY CV-mortality Cox model on TRAIN; evaluate on VALIDATION only."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from modules.complication_intelligence.cardiovascular.survival.model import (
    CoxRiskModel,
    bootstrap_c_index,
    c_index,
    choose_penalizer,
    fit_cox,
    horizon_calibration,
    ph_test,
)
from modules.complication_intelligence.training.data import load_manifest, load_split
from modules.complication_intelligence.training.train import (
    CONFIG_FILE,
    save_artifacts,
)
from modules.early_detection.training.train import library_versions
from shared.data_processing.features import FeatureSpec
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

NAME = "cardiovascular_survival"
DISCLAIMER = (
    "EXPLORATORY research output - not a clinical tool. Few cardiovascular deaths in the "
    "training data; not used for model selection or performance claims."
)
# lifelines column names mirrored in metadata
COEF_COLUMNS = {"coef": "coef", "exp(coef)": "hazard_ratio_per_sd", "p": "p"}


class TooManyPredictorsError(ValueError):
    """Raised when the survival model lists more predictors than ``max_predictors``."""


@dataclass
class SurvivalResult:
    name: str
    events: dict[str, int]
    n: dict[str, int]
    penalizer: float
    penalizer_cv: dict[str, dict[str, float]]
    coefficients: list[dict[str, Any]]
    ph: list[dict[str, Any]]
    c_index_train: float
    c_index_val: dict[str, float]
    calibration: dict[str, Any]
    concerns: list[str]
    metadata: dict[str, Any]
    model: CoxRiskModel = field(repr=False)


def _clean(df: pd.DataFrame, s_cfg: dict[str, Any]) -> pd.DataFrame:
    keep = df[s_cfg["time"]].notna() & df[s_cfg["event"]].notna() & (df[s_cfg["time"]] > 0)
    return df.loc[keep].reset_index(drop=True)


def _version(cfg: dict[str, Any], entry: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "survival": cfg["modelling"]["survival"],
            "dataset": cfg["complications"][NAME],
            "train": entry["splits"]["train"]["sha256"],
            "val": entry["splits"]["val"]["sha256"],
        },
        sort_keys=True,
        default=str,
    )
    return f"module_b-{NAME}-coxph-{hashlib.sha256(payload.encode()).hexdigest()[:10]}"


def train_survival_model(
    cfg: dict[str, Any], train_df: pd.DataFrame, val_df: pd.DataFrame, manifest: dict[str, Any]
) -> SurvivalResult:
    s_cfg = cfg["modelling"]["survival"]
    seed = int(cfg["modelling"]["seed"])
    preds = list(s_cfg["predictors"])
    if len(preds) > int(s_cfg["max_predictors"]):
        raise TooManyPredictorsError(f"{len(preds)} predictors > {s_cfg['max_predictors']}")
    forb = cfg["complications"][NAME]["forbidden"]
    FeatureSpec(preds, [], list(forb.get("columns", [])), list(forb.get("patterns", []))).check()
    time, event = s_cfg["time"], s_cfg["event"]
    tr, va = _clean(train_df, s_cfg), _clean(val_df, s_cfg)
    events = {"train": int(tr[event].sum()), "val": int(va[event].sum())}
    log.info(
        "survival: train %d (%d events), val %d (%d events)",
        len(tr),
        events["train"],
        len(va),
        events["val"],
    )

    pen, pen_cv = choose_penalizer(tr, s_cfg, seed)
    model = fit_cox(
        tr, preds, time, event, pen, float(s_cfg["l1_ratio"]), float(s_cfg["horizon_months"])
    )
    summ = model.fitter.summary
    coefs = [
        {"predictor": str(i), **{v: float(summ.loc[i, k]) for k, v in COEF_COLUMNS.items()}}
        for i in summ.index
    ]
    ph = ph_test(model, tr, s_cfg)
    b = cfg["modelling"]["bootstrap"]
    c_val = bootstrap_c_index(model, va, time, event, int(b["n"]), float(b["ci"]), seed)
    calib = horizon_calibration(model, va, s_cfg)
    concerns = [
        f"exploratory: {events['train']} train / {events['val']} validation cardiovascular "
        f"deaths ({events['train'] / len(preds):.1f} train events per predictor)"
    ]
    violations = [r["predictor"] for r in ph if r["violation"]]
    if violations:
        concerns.append(
            f"proportional hazards: Schoenfeld p < {s_cfg['ph_test']['alpha']} for "
            f"{', '.join(violations)}"
        )
    if not calib["all_groups_have_events"]:
        concerns.append("5-year calibration: at least one risk group has no event by 5 years")
    entry = manifest["complications"][NAME]
    metadata = {
        "module": "complication_intelligence",
        "complication": NAME,
        "label": event,
        "exploratory": True,
        "status_note": cfg["complications"][NAME].get("status_note"),
        "version": _version(cfg, entry),
        "model_type": "cox_ph_ridge",
        "estimator": "lifelines.CoxPHFitter",
        "hyperparameters": {"penalizer": pen, "l1_ratio": float(s_cfg["l1_ratio"])},
        "preregistered_rules": {
            k: s_cfg[k]
            for k in (
                "max_predictors",
                "penalizer_grid",
                "cv_folds",
                "horizon_months",
                "calibration_groups",
                "ph_test",
            )
        },
        "selection": {"penalizer_cv_c_index_train": pen_cv, "chosen": pen},
        "predictors": preds,
        "core_fields": list(s_cfg["core_fields"]),
        "age_top_code": float(train_df["RIDAGEYR"].max()),
        "coefficients": coefs,
        "proportional_hazards": ph,
        "events": events,
        "training_data": {
            "splits_manifest": cfg["output"]["splits_manifest"],
            "train": {
                "file": entry["splits"]["train"]["file"],
                "sha256": entry["splits"]["train"]["sha256"],
                "rows": len(tr),
                "events": events["train"],
            },
            "val": {
                "file": entry["splits"]["val"]["file"],
                "sha256": entry["splits"]["val"]["sha256"],
                "rows": len(va),
                "events": events["val"],
            },
            "test": "not used in Phase 05 (evaluated in Phase 07)",
        },
        "validation_metrics": {
            "c_index": c_val,
            "c_index_train_apparent": c_index(model, tr, time, event),
            "horizon_calibration": calib,
        },
        "concerns": concerns,
        "seed": seed,
        "libraries": {**library_versions(), "lifelines": _lifelines_version()},
        "config": CONFIG_FILE,
        "disclaimer": DISCLAIMER,
    }
    return SurvivalResult(
        name=NAME,
        events=events,
        n={"train": len(tr), "val": len(va)},
        penalizer=pen,
        penalizer_cv=pen_cv,
        coefficients=coefs,
        ph=ph,
        c_index_train=metadata["validation_metrics"]["c_index_train_apparent"],
        c_index_val=c_val,
        calibration=calib,
        concerns=concerns,
        metadata=metadata,
        model=model,
    )


def _lifelines_version() -> str:
    from importlib.metadata import version

    return version("lifelines")


def train_survival(cfg: dict[str, Any], root: Path) -> SurvivalResult:
    manifest = load_manifest(cfg, root)
    train_df = load_split(NAME, "train", cfg, root, manifest)
    val_df = load_split(NAME, "val", cfg, root, manifest)
    res = train_survival_model(cfg, train_df, val_df, manifest)
    models_dir = root / cfg["modelling"]["output"]["models_dir"]
    res.metadata = save_artifacts(NAME, res.model, res.metadata, models_dir, root)
    return res


__all__ = [
    "NAME",
    "SurvivalResult",
    "TooManyPredictorsError",
    "train_survival",
    "train_survival_model",
]
