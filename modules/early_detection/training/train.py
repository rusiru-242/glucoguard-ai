"""Module A training: tune -> select -> survey-weight check -> calibrate -> threshold -> save.

Everything here uses TRAIN (fitting, tuning, calibration) and VALIDATION (comparison,
weighting decision, thresholds, subgroup check) only. The test split is never loaded.
"""

from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

from modules.early_detection.prediction.schema import missing_core_mask
from modules.early_detection.training.calibration import CalibratedModel, calibrate
from modules.early_detection.training.data import (
    LabelData,
    effective_data_config,
    feature_spec,
    label_data,
    load_data_config,
    load_manifest,
    load_split,
    normalise_weights,
)
from modules.early_detection.training.models import build_pipeline, model_names
from modules.early_detection.training.thresholds import choose_threshold
from modules.early_detection.training.tuning import TuningResult, select_model, tune
from shared.evaluation.metrics import (
    calibration_table,
    max_calibration_error,
    ranking_metrics,
    threshold_metrics,
)
from shared.utilities.download import sha256_file
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. Estimates a screening category "
    "from survey data; it does not diagnose diabetes or prediabetes."
)
LIBRARIES = ["scikit-learn", "xgboost", "lightgbm", "numpy", "pandas", "scipy", "joblib"]


@dataclass
class CandidateResult:
    name: str
    tuning: TuningResult
    apparent: dict[str, float]  # in-sample (TRAIN) ranking metrics: overfitting check
    val: dict[str, float]
    val_weighted: dict[str, float]
    threshold: float
    at_threshold: dict[str, Any]
    val_proba: np.ndarray = field(repr=False)


@dataclass
class LabelResult:
    label: str
    role: str
    primary_metric: str
    n: dict[str, int]
    prevalence: dict[str, float]
    candidates: dict[str, CandidateResult]
    selected: str
    selection_reason: str
    weighting: dict[str, Any]
    calibration: dict[str, Any]
    final: dict[str, Any]
    subgroups: list[dict[str, Any]]
    concerns: list[str]
    data_notes: dict[str, Any]
    metadata: dict[str, Any]
    model: CalibratedModel = field(repr=False)
    val_proba: np.ndarray = field(repr=False)
    y_val: np.ndarray = field(repr=False)


def library_versions() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for lib in LIBRARIES:
        try:
            out[lib] = version(lib)
        except PackageNotFoundError:
            out[lib] = "not installed"
    return out


def _evaluate_candidate(
    name: str,
    t: TuningResult,
    tr: LabelData,
    va: LabelData,
    rule: dict[str, Any],
) -> CandidateResult:
    p_val = t.estimator.predict_proba(va.X)[:, 1]
    p_tr = t.estimator.predict_proba(tr.X)[:, 1]
    thr = choose_threshold(va.y, p_val, rule)
    return CandidateResult(
        name=name,
        tuning=t,
        apparent=ranking_metrics(tr.y, p_tr),
        val=ranking_metrics(va.y, p_val),
        val_weighted=ranking_metrics(va.y, p_val, va.weights),
        threshold=thr,
        at_threshold=threshold_metrics(va.y, p_val, thr),
        val_proba=p_val,
    )


def _weighting(
    selected: CandidateResult,
    data_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    tr: LabelData,
    va: LabelData,
    metric: str,
) -> tuple[Any, np.ndarray | None, dict[str, Any]]:
    """Refit the selected model with survey weights; keep it only if it clearly helps."""
    sw = train_cfg["survey_weights"]
    unfitted = build_pipeline(selected.name, data_cfg, train_cfg, tr.y)
    unfitted.set_params(**{f"clf__{k}": v for k, v in selected.tuning.best_params.items()})
    w_train = normalise_weights(tr.weights)
    weighted = clone(unfitted).fit(tr.X, tr.y, clf__sample_weight=w_train)
    p_w = weighted.predict_proba(va.X)[:, 1]

    variants = {
        "unweighted": {
            "val": selected.val,
            "val_weighted": selected.val_weighted,
        },
        "weighted": {
            "val": ranking_metrics(va.y, p_w),
            "val_weighted": ranking_metrics(va.y, p_w, va.weights),
        },
    }
    gain = (
        variants["weighted"]["val_weighted"][metric]
        - variants["unweighted"]["val_weighted"][metric]
    )
    keep = "weighted" if gain >= float(sw["min_gain"]) else "unweighted"
    reason = (
        f"survey-weighted validation {metric}: weighted model "
        f"{variants['weighted']['val_weighted'][metric]:.4f} vs unweighted "
        f"{variants['unweighted']['val_weighted'][metric]:.4f} (difference {gain:+.4f}; "
        f"the weighted model is kept only if the gain is >= {sw['min_gain']})"
    )
    info = {"column": sw["column"], "variants": variants, "kept": keep, "reason": reason}
    if keep == "weighted":
        return (weighted, unfitted), w_train, info
    return (selected.tuning.estimator, unfitted), None, info


def _subgroups(
    va: LabelData, p: np.ndarray, overall_auc: float, cfg: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = []
    drop = float(cfg["max_auc_drop"])
    min_pos = int(cfg["min_positives"])
    for col in cfg["columns"]:
        values = va.frame[col].astype("string").fillna("Missing")
        for g in sorted(values.unique()):
            m = (values == g).to_numpy()
            y, pg = va.y[m], p[m]
            pos, neg = int(y.sum()), int((1 - y).sum())
            met = ranking_metrics(y, pg)
            unstable = pos < min_pos or neg < min_pos
            flagged = bool(np.isfinite(met["roc_auc"]) and met["roc_auc"] < overall_auc - drop)
            rows.append(
                {
                    "variable": col,
                    "group": str(g),
                    "n": int(m.sum()),
                    "positives": pos,
                    "roc_auc": met["roc_auc"],
                    "pr_auc": met["pr_auc"],
                    "prevalence": met["prevalence"],
                    "mean_predicted": float(pg.mean()) if len(pg) else float("nan"),
                    "flagged": flagged,
                    "unstable": unstable,
                }
            )
    return rows


AGE_TOP_CODE = 80.0


def _data_notes(va: LabelData) -> dict[str, Any]:
    """Validation-sample facts used in the limitations section of the report."""
    f = va.frame
    n = len(f)
    missing = missing_core_mask(f)
    method = f["bp_method"].astype("string").fillna("Missing")
    by_method = {}
    for m in sorted(method.unique()):
        sel = method == m
        by_method[str(m)] = {
            "n": int(sel.sum()),
            "share": float(sel.mean()),
            "sbp_mean": float(f.loc[sel, "sbp_mean"].mean()),
            "dbp_mean": float(f.loc[sel, "dbp_mean"].mean()),
        }
    return {
        "n": n,
        "insufficient_data": {"n": int(missing.sum()), "share": float(missing.mean())},
        "age_top_coded": {
            "n": int((f["RIDAGEYR"] >= AGE_TOP_CODE).sum()),
            "share": float((f["RIDAGEYR"] >= AGE_TOP_CODE).mean()),
        },
        "bp_method": by_method,
    }


def _concerns(
    sel: CandidateResult,
    calib: dict[str, Any],
    subgroups: list[dict[str, Any]],
    metric: str,
    cfg: dict[str, Any],
) -> list[str]:
    c = cfg["concerns"]
    out = []
    cv_mean = sel.tuning.cv[metric]["mean"]
    if abs(cv_mean - sel.val[metric]) > float(c["cv_val_gap"]):
        out.append(
            f"CV vs validation gap in {metric}: CV mean {cv_mean:.4f}, validation "
            f"{sel.val[metric]:.4f} (> {c['cv_val_gap']})"
        )
    if sel.apparent[metric] - cv_mean > float(c["train_cv_gap"]):
        out.append(
            f"overfitting: in-sample TRAIN {metric} {sel.apparent[metric]:.4f} vs CV mean "
            f"{cv_mean:.4f} (gap > {c['train_cv_gap']})"
        )
    if calib["max_error_after"] > float(c["max_calibration_error"]):
        out.append(
            f"calibration: max |observed - predicted| on validation {calib['max_error_after']:.3f} "
            f"in a bin with n >= 50 (> {c['max_calibration_error']})"
        )
    for r in subgroups:
        if r["flagged"]:
            note = " (few cases; unstable)" if r["unstable"] else ""
            out.append(
                f"subgroup {r['variable']}={r['group']}: ROC-AUC {r['roc_auc']:.3f} is more than "
                f"{cfg['subgroups']['max_auc_drop']} below overall{note}"
            )
    return out


def _flag_metadata(lab_cfg: dict[str, Any], final: dict[str, Any]) -> dict[str, Any] | None:
    """User-facing flag set by this model (e.g. recommend_lab_test) and its validation yield."""
    flag = lab_cfg.get("flag")
    if not flag:
        return None
    t, tw = final["at_threshold"], final["at_threshold_weighted"]
    keys = {
        "ppv": "precision",
        "npv": "npv",
        "flag_rate": "positive_rate",
        "sensitivity": "recall",
        "specificity": "specificity",
    }
    return {
        "name": flag["name"],
        "display": flag["display"],
        "threshold": final["threshold"],
        "validation": {k: t[v] for k, v in keys.items()},
        "validation_weighted": {k: tw[v] for k, v in keys.items()},
    }


def _version(label: str, model: str, train_cfg: dict[str, Any], manifest: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "config": train_cfg,
            "train": manifest["splits"]["train"]["sha256"],
            "val": manifest["splits"]["val"]["sha256"],
        },
        sort_keys=True,
        default=str,
    )
    return f"module_a-{label}-{model}-{hashlib.sha256(payload.encode()).hexdigest()[:10]}"


def train_label(
    label: str,
    data_cfg: dict[str, Any],
    train_cfg: dict[str, Any],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    manifest: dict[str, Any],
) -> LabelResult:
    lab_cfg = train_cfg["labels"][label]
    metric = lab_cfg["primary_metric"]
    seed = int(train_cfg["seed"])
    spec = feature_spec(data_cfg)
    wcol = train_cfg["survey_weights"]["column"]
    tr = label_data(train_df, spec, label, wcol)
    va = label_data(val_df, spec, label, wcol)
    log.info(
        "%s: train %d rows (%d positive), val %d rows", label, len(tr.y), tr.y.sum(), len(va.y)
    )

    candidates: dict[str, CandidateResult] = {}
    for name in model_names(train_cfg):
        log.info("%s: tuning %s", label, name)
        t = tune(name, data_cfg, train_cfg, tr.X, tr.y, metric)
        candidates[name] = _evaluate_candidate(name, t, tr, va, lab_cfg["threshold"])
        log.info(
            "%s: %s CV %s %.4f +/- %.4f, val %.4f",
            label,
            name,
            metric,
            t.cv[metric]["mean"],
            t.cv[metric]["std"],
            candidates[name].val[metric],
        )

    selected, reason = select_model({n: c.tuning for n, c in candidates.items()}, metric, train_cfg)
    sel = candidates[selected]
    (base, unfitted), w_fit, weighting = _weighting(sel, data_cfg, train_cfg, tr, va, metric)

    cal = calibrate(base, unfitted, tr.X, tr.y, w_fit, train_cfg["calibration"], seed)
    model = cal.model
    p_before = model.predict_uncalibrated(va.X)
    p_after = model.predict_proba(va.X)[:, 1]
    bins = int(train_cfg["calibration"]["curve_bins"])
    table_before = calibration_table(va.y, p_before, bins)
    table_after = calibration_table(va.y, p_after, bins)
    calibration = {
        "method": cal.method,
        "cv_brier_train": cal.cv_brier,
        "val_brier_before": ranking_metrics(va.y, p_before)["brier"],
        "val_brier_after": ranking_metrics(va.y, p_after)["brier"],
        "val_brier_after_weighted": ranking_metrics(va.y, p_after, va.weights)["brier"],
        "val_roc_auc_before": ranking_metrics(va.y, p_before)["roc_auc"],
        "val_roc_auc_after": ranking_metrics(va.y, p_after)["roc_auc"],
        "curve_before": table_before,
        "curve_after": table_after,
        "max_error_before": max_calibration_error(table_before),
        "max_error_after": max_calibration_error(table_after),
    }

    threshold = choose_threshold(va.y, p_after, lab_cfg["threshold"])
    final = {
        "val": ranking_metrics(va.y, p_after),
        "val_weighted": ranking_metrics(va.y, p_after, va.weights),
        "threshold": threshold,
        "threshold_rule": lab_cfg["threshold"],
        "at_threshold": threshold_metrics(va.y, p_after, threshold),
        "at_threshold_weighted": threshold_metrics(va.y, p_after, threshold, va.weights),
    }
    subgroups = _subgroups(va, p_after, final["val"]["roc_auc"], train_cfg["subgroups"])
    concerns = _concerns(sel, calibration, subgroups, metric, train_cfg)

    metadata = {
        "module": "early_detection",
        "label": label,
        "role": lab_cfg["role"],
        "version": _version(label, selected, train_cfg, manifest),
        "model_type": selected,
        "estimator": type(sel.tuning.estimator.named_steps["clf"]).__name__,
        "hyperparameters": sel.tuning.best_params,
        "fixed_parameters": train_cfg["models"][selected].get("params") or {},
        "selection": {"primary_metric": metric, "reason": reason},
        "survey_weighting": {"kept": weighting["kept"], "reason": weighting["reason"]},
        "calibration": {"method": cal.method, "cv_brier_train": cal.cv_brier},
        "threshold": {
            "value": threshold,
            "rule": lab_cfg["threshold"],
            "chosen_on": "validation",
            "categories": train_cfg["risk_categories"],
        },
        "features": {"numeric": spec.numeric, "categorical": spec.categorical},
        "forbidden": {
            "columns": list(data_cfg["forbidden"].get("columns", [])),
            "patterns": list(data_cfg["forbidden"].get("patterns", [])),
        },
        "training_data": {
            "splits_manifest": data_cfg["output"]["splits_manifest"],
            "train": {
                "file": manifest["splits"]["train"]["file"],
                "sha256": manifest["splits"]["train"]["sha256"],
                "rows": len(tr.y),
                "positives": int(tr.y.sum()),
            },
            "val": {
                "file": manifest["splits"]["val"]["file"],
                "sha256": manifest["splits"]["val"]["sha256"],
                "rows": len(va.y),
                "positives": int(va.y.sum()),
            },
            "test": "not used in Phase 04 (evaluated in Phase 07)",
        },
        "flag": _flag_metadata(lab_cfg, final),
        "cv_metrics_train": sel.tuning.cv,
        "validation_metrics": final,
        "subgroup_check": {
            **train_cfg["subgroups"],
            "flagged": [f"{r['variable']}={r['group']}" for r in subgroups if r["flagged"]],
        },
        "seed": seed,
        "libraries": library_versions(),
        "config": "configs/module_a_training.yaml",
        "disclaimer": DISCLAIMER,
    }
    return LabelResult(
        label=label,
        role=lab_cfg["role"],
        primary_metric=metric,
        n={"train": len(tr.y), "val": len(va.y)},
        prevalence={"train": float(tr.y.mean()), "val": float(va.y.mean())},
        candidates=candidates,
        selected=selected,
        selection_reason=reason,
        weighting=weighting,
        calibration=calibration,
        final=final,
        subgroups=subgroups,
        concerns=concerns,
        data_notes=_data_notes(va),
        metadata=metadata,
        model=model,
        val_proba=p_after,
        y_val=va.y,
    )


def to_jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def save_artifacts(result: LabelResult, models_dir: Path, root: Path) -> Path:
    """models/module_a/<label>/model.joblib (git-ignored) + metadata.json (committed)."""
    out = models_dir / result.label
    out.mkdir(parents=True, exist_ok=True)
    model_path = out / "model.joblib"
    joblib.dump(result.model, model_path)
    meta = dict(result.metadata)
    meta["model_file"] = model_path.resolve().relative_to(root.resolve()).as_posix()
    meta["model_sha256"] = sha256_file(model_path)
    meta["created_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    result.metadata = meta
    (out / "metadata.json").write_text(
        json.dumps(to_jsonable(meta), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return out


def load_inputs(
    train_cfg: dict[str, Any], root: Path
) -> tuple[dict[str, Any], dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Effective data config, manifest, TRAIN and VALIDATION frames (never TEST)."""
    data_cfg = load_data_config(train_cfg)
    manifest = load_manifest(data_cfg, root)
    data_cfg = effective_data_config(data_cfg, manifest)
    train_df = load_split("train", data_cfg, root, manifest)
    val_df = load_split("val", data_cfg, root, manifest)
    return data_cfg, manifest, train_df, val_df


def train_all(
    train_cfg: dict[str, Any], root: Path, labels: list[str] | None = None
) -> list[LabelResult]:
    data_cfg, manifest, train_df, val_df = load_inputs(train_cfg, root)
    results = []
    for label in labels or list(train_cfg["labels"]):
        res = train_label(label, data_cfg, train_cfg, train_df, val_df, manifest)
        save_artifacts(res, root / train_cfg["output"]["models_dir"], root)
        results.append(res)
    return results


__all__ = [
    "DISCLAIMER",
    "CandidateResult",
    "LabelResult",
    "library_versions",
    "load_inputs",
    "save_artifacts",
    "train_all",
    "train_label",
]
