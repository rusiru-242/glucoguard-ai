"""Module C on the patient-grouped held-out test split (Phase 07, configs/evaluation_plan.yaml).

The saved random forest (sigmoid-calibrated) is loaded (hash checked), never retrained, and
scored at both stored operating points (primary, capacity) and the three presentation tiers.
All bootstrap CIs resample patients. Non-selected candidates are refitted on TRAIN from their
stored best hyperparameters (secondary, transparency only).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from modules.hospital_outcome.training.data import (
    data_spec_config,
    feature_spec,
    label_data,
    load_data_config,
    load_manifest,
    load_split,
    load_training_config,
)
from modules.hospital_outcome.training.features import AGE_BANDS
from modules.hospital_outcome.training.tiers import tier_summary
from modules.hospital_outcome.training.tuning import build_pipeline, routing
from shared.evaluation.lock import EvaluationSession
from shared.evaluation.metrics import ranking_metrics
from shared.evaluation.model_eval import (
    SELECTED_TOLERANCE,
    Candidate,
    candidates_block,
    check_reproduced,
    selected_block,
)
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

GROUPED = {"lightgbm", "xgboost", "catboost"}  # these request `groups` (inner early stopping)


def subgroup_values(frame: pd.DataFrame, variable: str) -> pd.Series:
    if variable == "age_band":
        return frame["age_ordinal"].map(lambda a: AGE_BANDS[int(a)] if pd.notna(a) else None)
    return frame[variable]


def evaluate_module_c(
    plan: dict[str, Any],
    root: Path,
    session: EvaluationSession,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = cfg if cfg is not None else load_training_config()
    data_cfg = load_data_config(cfg)
    manifest = load_manifest(data_cfg, root)
    spec_cfg = data_spec_config(data_cfg)
    spec = feature_spec(spec_cfg)
    label, gcol = cfg["label"], cfg["group_column"]
    tr = label_data(load_split("train", data_cfg, root, manifest), spec, label, gcol)
    va = label_data(load_split("val", data_cfg, root, manifest), spec, label, gcol)
    entry = manifest["splits"]["test"]
    test_df = session.read_test_split(root / entry["file"], entry["sha256"])
    te = label_data(test_df, spec, label, gcol)
    seen = set(np.unique(tr.groups))
    if not getattr(session, "validation_stand_in", False):  # dry run: val stands in for test
        seen |= set(np.unique(va.groups))
    overlap = set(np.unique(te.groups)) & seen
    if overlap:
        raise RuntimeError(f"{len(overlap)} test patients also appear in TRAIN/VALIDATION")

    mdir = root / cfg["output"]["models_dir"] / label
    meta = json.loads((mdir / "metadata.json").read_text(encoding="utf-8"))
    session.check_model(mdir / "model.joblib", meta["model_sha256"])
    model = joblib.load(mdir / "model.joblib")
    p_val = model.predict_proba(va.X)[:, 1]
    rep = check_reproduced(
        meta["validation_metrics"]["val"]["roc_auc"],
        ranking_metrics(va.y, p_val)["roc_auc"],
        "module C readmit_30d",
        SELECTED_TOLERANCE,
        strict=True,
    )
    p_test = model.predict_proba(te.X)[:, 1]
    ops = meta["operating_points"]
    thresholds = {k: float(ops[k]["threshold"]) for k in ("primary", "capacity")}
    tiers = meta["risk_tiers"]
    if tiers["bounds"] != thresholds:
        raise RuntimeError("risk tier bounds differ from the stored operating points")

    pc = plan["module_c"]
    block = selected_block(
        y_val=va.y,
        p_val=p_val,
        y_test=te.y,
        p_test=p_test,
        thresholds=thresholds,
        plan=plan,
        subgroups={v: subgroup_values(te.frame, v) for v in pc["subgroups"]},
        frame_test=te.frame,
        numeric=spec.numeric,
        categorical=spec.categorical,
        groups_val=va.groups,
        groups_test=te.groups,
        lift=True,
    )

    vm = json.loads((root / cfg["output"]["metrics_json"]).read_text(encoding="utf-8"))[label]
    cands = []
    for name, c in vm["candidates"].items():
        if name == meta["model_type"]:
            pv, pt = model.predict_uncalibrated(va.X), model.predict_uncalibrated(te.X)
        else:
            log.info("module C: refitting candidate %s on TRAIN", name)
            with routing():
                pipe = build_pipeline(name, spec_cfg, cfg)
                pipe.set_params(**{f"clf__{k}": v for k, v in c["best_params"].items()})
                pipe.fit(tr.X, tr.y, **({"groups": tr.groups} if name in GROUPED else {}))
            pv, pt = pipe.predict_proba(va.X)[:, 1], pipe.predict_proba(te.X)[:, 1]
        cands.append(
            Candidate(
                name=name,
                cv_mean=float(c["cv"]["roc_auc"]["mean"]),
                val_stored=float(
                    vm["calibration"]["val_roc_auc_before"]
                    if name == meta["model_type"]
                    else c["val"]["roc_auc"]
                ),  # selected: the deployed base (e.g. survey-weighted refit)
                p_val=np.asarray(pv, dtype=float),
                p_test=np.asarray(pt, dtype=float),
                refitted=name != meta["model_type"],
            )
        )
    secondary = candidates_block(cands, meta["model_type"], va.y, te.y, plan, te.groups)
    secondary["primary_metric_for_best_alternative"] = "roc_auc"

    model_result = {
        "id": f"module_c.{label}",
        "module": "C",
        "name": label,
        "label": label,
        "role": "primary",
        "selected_model": meta["model_type"],
        "calibration_method": meta["calibration"]["method"],
        "version": meta["version"],
        "primary_metric": "roc_auc",
        "validation_reproduced": rep,
        "validation_stored": {
            k: meta["validation_metrics"]["val"][k] for k in ("roc_auc", "pr_auc", "brier")
        },
        "validation_operating_points": {k: ops[k]["validation"] for k in ("primary", "capacity")},
        **block,
        "tiers": {
            "names": tiers["names"],
            "validation": tiers["validation"],
            "test": tier_summary(
                te.y, p_test, thresholds["primary"], thresholds["capacity"], tiers["names"]
            ),
        },
        "secondary": secondary,
    }
    return {
        "module": "C",
        "title": "Module C - 30-day readmission (patient-grouped UCI test split)",
        "test_split": {
            "file": entry["file"],
            "rows": int(len(test_df)),
            "patients": int(np.unique(te.groups).size),
            "patient_overlap_with_train_val": 0,
        },
        "models": {label: model_result},
        "extras": {},
    }


__all__ = ["evaluate_module_c", "subgroup_values"]
