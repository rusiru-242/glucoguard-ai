"""Module A on the held-out NHANES 2021-2023 cycle (Phase 07, configs/evaluation_plan.yaml).

The saved selected models are loaded (hash checked) and never retrained; their stored
validation thresholds are applied unchanged. TRAIN / VALIDATION are read with the Phase 04
loaders; the test split only through the evaluation session. Non-selected candidates are
refitted on TRAIN from their stored best hyperparameters (secondary, transparency only). The
Pima check model is a separate 3-feature logistic regression tuned on TRAIN only.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from modules.early_detection.prediction.schema import missing_core_mask
from modules.early_detection.training.data import (
    effective_data_config,
    feature_spec,
    label_data,
    load_data_config,
    load_manifest,
    load_split,
    load_training_config,
)
from modules.early_detection.training.models import build_pipeline
from modules.early_detection.training.tuning import tune
from shared.evaluation.evaluate import discrimination_only
from shared.evaluation.lock import EvaluationSession
from shared.evaluation.metrics import ranking_metrics, threshold_metrics
from shared.evaluation.model_eval import (
    SELECTED_TOLERANCE,
    Candidate,
    candidates_block,
    check_reproduced,
    selected_block,
)
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

AGE_TOP_CODE = 80.0
WEIGHTED_KEYS = {
    "sensitivity": "recall",
    "specificity": "specificity",
    "ppv": "precision",
    "npv": "npv",
    "flagged_share": "positive_rate",
}


def _load_model(root: Path, models_dir: str, label: str, session: EvaluationSession) -> Any:
    mdir = root / models_dir / label
    meta = json.loads((mdir / "metadata.json").read_text(encoding="utf-8"))
    path = mdir / "model.joblib"
    session.check_model(path, meta["model_sha256"])
    return joblib.load(path), meta


def _weighted(y: np.ndarray, p: np.ndarray, w: np.ndarray, thr: float) -> dict[str, Any]:
    r = ranking_metrics(y, p, w)
    t = threshold_metrics(y, p, thr, w)
    return {
        "roc_auc": r["roc_auc"],
        "pr_auc": r["pr_auc"],
        "brier": r["brier"],
        "prevalence": r["prevalence"],
        **{k: t[v] for k, v in WEIGHTED_KEYS.items()},
    }


def _unweighted(y: np.ndarray, p: np.ndarray, thr: float) -> dict[str, Any]:
    r = ranking_metrics(y, p)
    t = threshold_metrics(y, p, thr)
    return {
        "roc_auc": r["roc_auc"],
        "pr_auc": r["pr_auc"],
        "brier": r["brier"],
        "prevalence": r["prevalence"],
        **{k: t[v] for k, v in WEIGHTED_KEYS.items()},
    }


def _fpg(
    model: Any,
    test_df: pd.DataFrame,
    spec: Any,
    label: str,
    thr: float,
    plan: dict[str, Any],
) -> dict[str, Any]:
    fpg_label = plan["module_a"]["extras"]["fpg_sensitivity_labels"]["labels"][label]
    from shared.data_processing.features import make_feature_matrix

    sub = test_df.loc[test_df[fpg_label].notna()].reset_index(drop=True)
    if sub.empty or sub[fpg_label].nunique() < 2:
        return {"label": fpg_label, "n": int(len(sub)), "note": "not estimable"}
    y = sub[fpg_label].astype(int).to_numpy()
    p = model.predict_proba(make_feature_matrix(sub, spec))[:, 1]
    t = threshold_metrics(y, p, thr)
    return {
        "label": fpg_label,
        "population": "fasting subsample",
        **discrimination_only(y, p, plan),
        "prevalence": float(y.mean()),
        "sensitivity": t["recall"],
        "specificity": t["specificity"],
        "ppv": t["precision"],
    }


def _test_notes(frame: pd.DataFrame, block: dict[str, Any]) -> dict[str, Any]:
    missing = missing_core_mask(frame)
    calib = block["test"]["calibration"]
    worst = max(
        (r for r in calib["curve"] if r["n"] >= calib["max_bin_error_min_n"]),
        key=lambda r: abs(r["observed"] - r["mean_predicted"]),
        default=None,
    )
    return {
        "n": int(len(frame)),
        "insufficient_data": {"n": int(missing.sum()), "share": float(missing.mean())},
        "age_top_coded": {
            "n": int((frame["RIDAGEYR"] >= AGE_TOP_CODE).sum()),
            "share": float((frame["RIDAGEYR"] >= AGE_TOP_CODE).mean()),
        },
        "worst_calibration_bin": worst,
        "mexican_american": [
            r
            for r in block["subgroups"]
            if r["variable"] == "RIDRETH3" and r["group"] == "mexican_american"
        ],
    }


def _candidates(
    label: str,
    model: Any,
    selected: str,
    vm: dict[str, Any],
    data_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    tr: Any,
    va: Any,
    te: Any,
    plan: dict[str, Any],
) -> dict[str, Any]:
    metric = vm["primary_metric"]
    out = []
    for name, c in vm["candidates"].items():
        if name == selected:
            p_val, p_test = model.predict_uncalibrated(va.X), model.predict_uncalibrated(te.X)
        else:
            log.info("module A %s: refitting candidate %s on TRAIN", label, name)
            pipe = build_pipeline(name, data_cfg, train_cfg, tr.y)
            pipe.set_params(**{f"clf__{k}": v for k, v in c["best_params"].items()})
            pipe.fit(tr.X, tr.y)
            p_val, p_test = pipe.predict_proba(va.X)[:, 1], pipe.predict_proba(te.X)[:, 1]
        out.append(
            Candidate(
                name=name,
                cv_mean=float(c["cv"][metric]["mean"]),
                val_stored=float(
                    vm["calibration"]["val_roc_auc_before"]
                    if name == selected
                    else c["val"]["roc_auc"]
                ),  # selected: the deployed base (e.g. survey-weighted refit)
                p_val=np.asarray(p_val, dtype=float),
                p_test=np.asarray(p_test, dtype=float),
                refitted=name != selected,
            )
        )
    block = candidates_block(out, selected, va.y, te.y, plan)
    block["primary_metric_for_best_alternative"] = metric
    return block


def _distribution(s: pd.Series) -> dict[str, Any]:
    x = pd.to_numeric(s, errors="coerce")
    if x.notna().sum() == 0:  # e.g. rows with no BP reading at all
        nan = float("nan")
        return {"n": 0, "missing_share": 1.0 if len(x) else nan, "mean": nan, "sd": nan,
                "q25": nan, "median": nan, "q75": nan}  # fmt: skip
    return {
        "n": int(x.notna().sum()),
        "missing_share": float(x.isna().mean()),
        "mean": float(x.mean()),
        "sd": float(x.std()),
        "q25": float(x.quantile(0.25)),
        "median": float(x.median()),
        "q75": float(x.quantile(0.75)),
    }


def bp_method_table(frames: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    rows = []
    for split, f in frames.items():
        method = f["bp_method"].astype("string").fillna("Missing")
        for m in sorted(method.unique()):
            sel = method == m
            rows.append(
                {
                    "split": split,
                    "bp_method": str(m),
                    "n": int(sel.sum()),
                    "share": float(sel.mean()),
                    "sbp_mean": _distribution(f.loc[sel, "sbp_mean"]),
                    "dbp_mean": _distribution(f.loc[sel, "dbp_mean"]),
                }
            )
    return rows


def hba1c_context(val: pd.DataFrame, test: pd.DataFrame) -> dict[str, Any]:
    def one(f: pd.DataFrame) -> dict[str, Any]:
        a1c = pd.to_numeric(f["LBXGH"], errors="coerce")
        return {
            "n": int(a1c.notna().sum()),
            "mean": float(a1c.mean()),
            "share_ge_5_7": float((a1c >= 5.7).mean()),
            "share_ge_6_5": float((a1c >= 6.5).mean()),
        }

    return {
        "status": "instrument / lab method not identifiable from stored columns; context only",
        "validation": one(val),
        "test": one(test),
    }


def pima_check(
    root: Path,
    manifest: dict[str, Any],
    data_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    plan: dict[str, Any],
    session: EvaluationSession,
) -> dict[str, Any]:
    """LIMITED sanity check: 3-feature LR tuned on TRAIN only, scored on NHANES test and Pima."""
    pc = plan["module_a"]["extras"]["pima_sanity_check"]
    feats = list(pc["features"])
    entry = manifest["external"]["pima_check"]
    path = root / entry["file"]
    session.record_file("external_files", path)
    pima = pd.read_parquet(path)
    complete = pima.dropna(subset=feats + [pc["pima_label"]]).reset_index(drop=True)
    cfg = copy.deepcopy(data_cfg)
    cfg["features"] = {"numeric": feats, "categorical": []}
    spec = feature_spec(cfg)
    tcfg = copy.deepcopy(train_cfg)
    wcol = train_cfg["survey_weights"]["column"]
    women = test_df["RIAGENDR"].astype("string") == "female"
    from shared.data_processing.features import make_feature_matrix

    out: dict[str, Any] = {
        "label": pc["label"],
        "features": feats,
        "pima_rows": int(len(pima)),
        "pima_complete_cases": int(len(complete)),
        "pima_positives": int(complete[pc["pima_label"]].sum()),
        "models": {},
    }
    for label in pc["nhanes_labels"]:
        metric = train_cfg["labels"][label]["primary_metric"]
        tr = label_data(train_df, spec, label, wcol)
        t = tune("logistic_regression", cfg, tcfg, tr.X, tr.y, metric)
        te = label_data(test_df, spec, label, wcol)
        te_w = label_data(test_df.loc[women].reset_index(drop=True), spec, label, wcol)
        p_pima = t.estimator.predict_proba(make_feature_matrix(complete, spec))[:, 1]
        out["models"][label] = {
            "best_params": t.best_params,
            "cv_train": t.cv,
            "nhanes_test": discrimination_only(te.y, t.estimator.predict_proba(te.X)[:, 1], plan),
            "nhanes_test_women": discrimination_only(
                te_w.y, t.estimator.predict_proba(te_w.X)[:, 1], plan
            ),
            "pima": discrimination_only(
                complete[pc["pima_label"]].astype(int).to_numpy(), p_pima, plan
            ),
        }
    return out


def evaluate_module_a(
    plan: dict[str, Any],
    root: Path,
    session: EvaluationSession,
    train_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    train_cfg = train_cfg if train_cfg is not None else load_training_config()
    raw_cfg = load_data_config(train_cfg)
    manifest = load_manifest(raw_cfg, root)
    data_cfg = effective_data_config(raw_cfg, manifest)
    spec = feature_spec(data_cfg)
    wcol = train_cfg["survey_weights"]["column"]
    train_df = load_split("train", data_cfg, root, manifest)
    val_df = load_split("val", data_cfg, root, manifest)
    entry = manifest["splits"]["test"]
    test_df = session.read_test_split(root / entry["file"], entry["sha256"])
    vm_all = json.loads((root / train_cfg["output"]["metrics_json"]).read_text(encoding="utf-8"))
    pa = plan["module_a"]

    models: dict[str, Any] = {}
    for item in pa["primary"]:
        label = item["label"]
        model, meta = _load_model(root, train_cfg["output"]["models_dir"], label, session)
        tr = label_data(train_df, spec, label, wcol)
        va = label_data(val_df, spec, label, wcol)
        te = label_data(test_df, spec, label, wcol)
        p_val = model.predict_proba(va.X)[:, 1]
        rep = check_reproduced(
            meta["validation_metrics"]["val"]["roc_auc"],
            ranking_metrics(va.y, p_val)["roc_auc"],
            f"module A {label}",
            SELECTED_TOLERANCE,
            strict=True,
        )
        p_test = model.predict_proba(te.X)[:, 1]
        thr = float(meta["threshold"]["value"])
        sub_values = {c: te.frame[c] for c in pa["subgroups"]}
        block = selected_block(
            y_val=va.y,
            p_val=p_val,
            y_test=te.y,
            p_test=p_test,
            thresholds={"primary": thr},
            plan=plan,
            subgroups=sub_values,
            frame_test=te.frame,
            numeric=spec.numeric,
            categorical=spec.categorical,
        )
        models[label] = {
            "id": f"module_a.{label}",
            "module": "A",
            "name": label,
            "label": label,
            "role": item.get("note", "primary"),
            "selected_model": meta["model_type"],
            "calibration_method": meta["calibration"]["method"],
            "version": meta["version"],
            "primary_metric": item["primary_metric"],
            "flag": meta.get("flag"),
            "validation_reproduced": rep,
            "validation_stored": {
                "roc_auc": meta["validation_metrics"]["val"]["roc_auc"],
                "pr_auc": meta["validation_metrics"]["val"]["pr_auc"],
                "brier": meta["validation_metrics"]["val"]["brier"],
            },
            **block,
            "survey_weighted": {
                "weight": wcol,
                "note": pa["extras"]["survey_weighted"]["note"],
                "unweighted": _unweighted(te.y, p_test, thr),
                "weighted": _weighted(te.y, p_test, te.weights, thr),
            },
            "fpg_sensitivity": _fpg(model, test_df, spec, label, thr, plan),
            "test_notes": _test_notes(te.frame, block),
            "secondary": _candidates(
                label,
                model,
                meta["model_type"],
                vm_all[label],
                data_cfg,
                train_cfg,
                tr,
                va,
                te,
                plan,
            ),
        }
    return {
        "module": "A",
        "title": "Module A - early detection (NHANES 2021-2023 test cycle)",
        "test_split": {"file": entry["file"], "rows": int(len(test_df))},
        "models": models,
        "extras": {
            "bp_method": bp_method_table({"train": train_df, "test": test_df}),
            "hba1c_instrument": hba1c_context(val_df, test_df),
            "pima_check": pima_check(
                root, manifest, data_cfg, train_cfg, train_df, test_df, plan, session
            ),
        },
    }


__all__ = ["bp_method_table", "evaluate_module_a", "hba1c_context", "pima_check"]
