"""Module B classifier training: tune -> select -> calibrate -> threshold -> evaluate -> save.

Per complication (kidney, cardiovascular, eye, neuropathy), using TRAIN (tuning, fitting,
calibration) and VALIDATION (comparison, threshold, bootstrap CIs, subgroups) only. Every rule
applied here is the one pre-registered in ``configs/module_b.yaml`` (``modelling``). The test
splits are never loaded.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

from modules.complication_intelligence.training.calibration import calibrate
from modules.complication_intelligence.training.data import (
    LabelData,
    check_feature_budget,
    classifier_data_config,
    dataset_name,
    feature_spec,
    label_data,
    load_manifest,
    load_split,
)
from modules.complication_intelligence.training.tuning import (
    TuningResult,
    build_pipeline,
    select_model,
    tune,
)
from modules.early_detection.training.calibration import CalibratedModel
from modules.early_detection.training.thresholds import choose_threshold
from modules.early_detection.training.train import library_versions, to_jsonable
from shared.evaluation.metrics import (
    bootstrap_ci,
    calibration_table,
    max_calibration_error,
    paired_bootstrap_diff,
    ranking_metrics,
    threshold_metrics,
)
from shared.utilities.download import sha256_file
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. Estimates how strongly a patient's "
    "profile is associated with a complication in cross-sectional NHANES survey data; it does "
    "not diagnose the complication or predict whether it will develop."
)
CONFIG_FILE = "configs/module_b.yaml"
AGE_BINS = [20, 40, 60, np.inf]
AGE_LABELS = ["20-39", "40-59", "60+"]
RACE_COLUMNS = ("RIDRETH3", "RIDRETH1")

# Reporting flags only (they never change selection, calibration or thresholds).
REPORT_FLAGS = {"train_cv_gap": 0.05, "cv_val_gap": 0.05, "max_calibration_error": 0.05}


@dataclass
class CandidateResult:
    name: str
    tuning: TuningResult
    apparent: dict[str, float]  # in-sample TRAIN metrics: overfitting check
    val: dict[str, float]
    val_ci: dict[str, dict[str, float]]
    val_proba: np.ndarray = field(repr=False)


@dataclass
class ClassifierResult:
    name: str
    label: str
    primary_metric: str
    n: dict[str, int]
    prevalence: dict[str, float]
    feature_budget: dict[str, Any]
    candidates: dict[str, CandidateResult]
    selected: str
    selection_reason: str
    calibration: dict[str, Any]
    final: dict[str, Any]
    subgroups: list[dict[str, Any]]
    sensitivity: dict[str, Any]
    concerns: list[str]
    data_notes: dict[str, Any]
    metadata: dict[str, Any]
    model: CalibratedModel = field(repr=False)
    val_proba: np.ndarray = field(repr=False)
    y_val: np.ndarray = field(repr=False)

    @property
    def stem(self) -> str:
        """File stem for figures: the label, or the classifier name when it shares a dataset."""
        same = self.metadata.get("dataset", self.name) == self.name
        return self.label if same else self.name


def _boot(y: np.ndarray, p: np.ndarray, modelling: dict[str, Any]) -> dict[str, dict[str, float]]:
    b = modelling["bootstrap"]
    return {
        m: bootstrap_ci(y, p, m, n=int(b["n"]), ci=float(b["ci"]), seed=int(modelling["seed"]))
        for m in ("roc_auc", "pr_auc")
    }


def _evaluate_candidate(
    name: str, t: TuningResult, tr: LabelData, va: LabelData, modelling: dict[str, Any]
) -> CandidateResult:
    p_val = t.estimator.predict_proba(va.X)[:, 1]
    p_tr = t.estimator.predict_proba(tr.X)[:, 1]
    return CandidateResult(
        name=name,
        tuning=t,
        apparent=ranking_metrics(tr.y, p_tr),
        val=ranking_metrics(va.y, p_val),
        val_ci=_boot(va.y, p_val, modelling),
        val_proba=p_val,
    )


def race_column(spec_categorical: list[str]) -> str:
    for c in RACE_COLUMNS:
        if c in spec_categorical:
            return c
    raise KeyError("no race/ethnicity column in the feature set")


def subgroup_values(frame: pd.DataFrame, variable: str, race_col: str) -> pd.Series:
    if variable == "age_group":
        out = pd.cut(frame["RIDAGEYR"], AGE_BINS, right=False, labels=AGE_LABELS)
        return out.astype("string").fillna("Missing")
    col = race_col if variable == "race" else variable
    return frame[col].astype("string").fillna("Missing")


def subgroups(
    va: LabelData, p: np.ndarray, overall_auc: float, modelling: dict[str, Any], race_col: str
) -> list[dict[str, Any]]:
    """ROC-AUC by subgroup; flagged only if > ``flag_auc_gap`` below overall AND the subgroup
    has >= ``min_positives_to_flag`` positives (pre-registered)."""
    cfg = modelling["subgroups"]
    gap = float(cfg["flag_auc_gap"])
    min_pos = int(cfg["min_positives_to_flag"])
    rows = []
    for var in cfg["columns"]:
        values = subgroup_values(va.frame, var, race_col)
        for g in sorted(values.unique()):
            m = (values == g).to_numpy()
            y, pg = va.y[m], p[m]
            pos = int(y.sum())
            met = ranking_metrics(y, pg)
            below = bool(np.isfinite(met["roc_auc"]) and met["roc_auc"] < overall_auc - gap)
            rows.append(
                {
                    "variable": "race" if var == "race" else var,
                    "column": race_col if var == "race" else var,
                    "group": str(g),
                    "n": int(m.sum()),
                    "positives": pos,
                    "roc_auc": met["roc_auc"],
                    "pr_auc": met["pr_auc"],
                    "prevalence": met["prevalence"],
                    "mean_predicted": float(pg.mean()) if len(pg) else float("nan"),
                    "below_gap": below,
                    "flagged": below and pos >= min_pos,
                    "unstable": pos < min_pos,
                }
            )
    return rows


def _calibration(
    model: CalibratedModel, va: LabelData, cal_info: Any, modelling: dict[str, Any]
) -> tuple[dict[str, Any], np.ndarray]:
    p_before = model.predict_uncalibrated(va.X)
    p_after = model.predict_proba(va.X)[:, 1]
    bins = int(modelling["calibration"]["curve_bins"])
    tb, ta = calibration_table(va.y, p_before, bins), calibration_table(va.y, p_after, bins)
    before, after = ranking_metrics(va.y, p_before), ranking_metrics(va.y, p_after)
    return {
        "method": cal_info.method,
        "rule": cal_info.rule,
        "cv_brier_train": cal_info.cv_brier,
        "val_brier_before": before["brier"],
        "val_brier_after": after["brier"],
        "val_roc_auc_before": before["roc_auc"],
        "val_roc_auc_after": after["roc_auc"],
        "curve_before": tb,
        "curve_after": ta,
        "max_error_before": max_calibration_error(tb),
        "max_error_after": max_calibration_error(ta),
        "mean_predicted_val": float(p_after.mean()),
        "observed_val": float(va.y.mean()),
    }, p_after


def _sensitivity_analyses(
    name: str,
    clf_cfg: dict[str, Any],
    data_cfg: dict[str, Any],
    modelling: dict[str, Any],
    selected: CandidateResult,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    label: str,
) -> dict[str, Any]:
    """Re-tune the selected model type without the listed features; paired bootstrap of the
    validation difference (full - reduced) on uncalibrated probabilities."""
    out: dict[str, Any] = {}
    b = modelling["bootstrap"]
    for key, sa in (clf_cfg.get("sensitivity_analyses") or {}).items():
        drop = list(sa["drop"])
        reduced_cfg = {
            **data_cfg,
            "features": {
                "numeric": [c for c in data_cfg["features"]["numeric"] if c not in drop],
                "categorical": [c for c in data_cfg["features"]["categorical"] if c not in drop],
            },
        }
        spec = feature_spec(reduced_cfg)
        tr, va = label_data(train_df, spec, label), label_data(val_df, spec, label)
        log.info("%s: sensitivity %s - re-tuning %s without %s", name, key, selected.name, drop)
        t = tune(selected.name, reduced_cfg, modelling, tr.X, tr.y)
        p_red = t.estimator.predict_proba(va.X)[:, 1]
        metric = modelling["primary_metric"]
        diffs = {
            m: paired_bootstrap_diff(
                va.y,
                selected.val_proba,
                p_red,
                m,
                n=int(b["n"]),
                ci=float(b["ci"]),
                seed=int(modelling["seed"]),
            )
            for m in ("roc_auc", "pr_auc")
        }
        out[key] = {
            "dropped": drop,
            "model": selected.name,
            "features": spec.all,
            "cv_reduced": t.cv,
            "cv_full": selected.tuning.cv,
            "cv_diff_mean": selected.tuning.cv[metric]["mean"] - t.cv[metric]["mean"],
            "val_full": selected.val,
            "val_reduced": ranking_metrics(va.y, p_red),
            "val_reduced_ci": _boot(va.y, p_red, modelling),
            "val_diff": diffs,
            "best_params_reduced": t.best_params,
            "note": "Reporting only; the selected model keeps the pre-registered feature list.",
        }
    return out


def _data_notes(va: LabelData, spec_all: list[str], age_top_code: float) -> dict[str, Any]:
    f = va.frame
    return {
        "n": len(f),
        "feature_missing_share_val": {c: float(f[c].isna().mean()) for c in spec_all},
        "age_top_code": age_top_code,
        "age_top_coded_val": int((f["RIDAGEYR"] >= age_top_code).sum()),
    }


def _concerns(
    sel: CandidateResult,
    calib: dict[str, Any],
    groups: list[dict[str, Any]],
    val_pos: int,
    final_ci: dict[str, dict[str, float]],
    modelling: dict[str, Any],
) -> list[str]:
    metric = modelling["primary_metric"]
    out = []
    lim = int(modelling["wide_ci_warning_below_positives"])
    if val_pos < lim:
        ci = final_ci[metric]
        out.append(
            f"wide CI: only {val_pos} validation positives (< {lim}); validation {metric} 95% CI "
            f"{ci['low']:.3f}-{ci['high']:.3f} (width {ci['high'] - ci['low']:.3f})"
        )
    cv_mean = sel.tuning.cv[metric]["mean"]
    if sel.apparent[metric] - cv_mean > REPORT_FLAGS["train_cv_gap"]:
        out.append(
            f"overfitting: in-sample TRAIN {metric} {sel.apparent[metric]:.4f} vs CV mean "
            f"{cv_mean:.4f} (gap > {REPORT_FLAGS['train_cv_gap']})"
        )
    if abs(cv_mean - sel.val[metric]) > REPORT_FLAGS["cv_val_gap"]:
        out.append(
            f"CV vs validation gap in {metric}: CV mean {cv_mean:.4f}, validation "
            f"{sel.val[metric]:.4f} (> {REPORT_FLAGS['cv_val_gap']})"
        )
    if calib["max_error_after"] > REPORT_FLAGS["max_calibration_error"]:
        out.append(
            f"calibration: max |observed - predicted| on validation {calib['max_error_after']:.3f} "
            f"in a bin with n >= 50 (> {REPORT_FLAGS['max_calibration_error']})"
        )
    for r in groups:
        if r["flagged"]:
            out.append(
                f"subgroup {r['variable']}={r['group']}: ROC-AUC {r['roc_auc']:.3f} is more than "
                f"{modelling['subgroups']['flag_auc_gap']} below overall "
                f"(n={r['n']}, positives={r['positives']})"
            )
    return out


def _version(name: str, model: str, cfg: dict[str, Any], entry: dict[str, Any]) -> str:
    """Hash of everything that defines this model: rules, candidate spaces, its own classifier
    entry, its dataset definition and the split files."""
    modelling = {k: v for k, v in cfg["modelling"].items() if k not in {"classifiers", "survival"}}
    payload = json.dumps(
        {
            "modelling": modelling,
            "classifier": cfg["modelling"]["classifiers"][name],
            "dataset": cfg["complications"][dataset_name(cfg, name)],
            "train": entry["splits"]["train"]["sha256"],
            "val": entry["splits"]["val"]["sha256"],
        },
        sort_keys=True,
        default=str,
    )
    return f"module_b-{name}-{model}-{hashlib.sha256(payload.encode()).hexdigest()[:10]}"


def preregistered_rules(modelling: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "primary_metric",
        "candidates",
        "tie_rule",
        "threshold",
        "calibration",
        "feature_budget",
        "cv",
        "search",
        "bootstrap",
        "subgroups",
        "wide_ci_warning_below_positives",
    ]
    return {k: modelling[k] for k in keys}


def train_classifier(
    name: str,
    cfg: dict[str, Any],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    manifest: dict[str, Any],
) -> ClassifierResult:
    modelling = cfg["modelling"]
    clf_cfg = modelling["classifiers"][name]
    label = clf_cfg["label"]
    metric = modelling["primary_metric"]
    seed = int(modelling["seed"])
    data_cfg = classifier_data_config(cfg, name)
    spec = feature_spec(data_cfg)
    tr, va = label_data(train_df, spec, label), label_data(val_df, spec, label)
    train_pos = int(tr.y.sum())
    budget = check_feature_budget(spec, train_pos, cfg)
    log.info(
        "%s: train %d (%d positive), val %d (%d positive); %d features, budget %d",
        name,
        len(tr.y),
        train_pos,
        len(va.y),
        int(va.y.sum()),
        len(spec.all),
        budget,
    )

    candidates: dict[str, CandidateResult] = {}
    for cand in modelling["candidates"]:
        log.info("%s: tuning %s", name, cand)
        t = tune(cand, data_cfg, modelling, tr.X, tr.y)
        candidates[cand] = _evaluate_candidate(cand, t, tr, va, modelling)
        log.info(
            "%s: %s CV %s %.4f +/- %.4f, val %.4f",
            name,
            cand,
            metric,
            t.cv[metric]["mean"],
            t.cv[metric]["std"],
            candidates[cand].val[metric],
        )

    selected, reason = select_model({n: c.tuning for n, c in candidates.items()}, modelling)
    sel = candidates[selected]
    unfitted = clone(build_pipeline(selected, data_cfg, modelling)).set_params(
        **{f"clf__{k}": v for k, v in sel.tuning.best_params.items()}
    )
    cal = calibrate(sel.tuning.estimator, unfitted, tr.X, tr.y, modelling["calibration"], seed)
    calibration, p_after = _calibration(cal.model, va, cal, modelling)

    threshold = choose_threshold(va.y, p_after, modelling["threshold"])
    at_thr = threshold_metrics(va.y, p_after, threshold)
    final_ci = _boot(va.y, p_after, modelling)
    final = {
        "val": ranking_metrics(va.y, p_after),
        "val_ci": final_ci,
        "threshold": threshold,
        "threshold_rule": modelling["threshold"],
        "at_threshold": at_thr,
    }
    race_col = race_column(spec.categorical)
    groups = subgroups(va, p_after, final["val"]["roc_auc"], modelling, race_col)
    sensitivity = _sensitivity_analyses(
        name, clf_cfg, data_cfg, modelling, sel, train_df, val_df, label
    )
    val_pos = int(va.y.sum())
    concerns = _concerns(sel, calibration, groups, val_pos, final_ci, modelling)
    entry = manifest["complications"][dataset_name(cfg, name)]
    budget_info = {
        "events_per_variable": int(modelling["feature_budget"]["events_per_variable"]),
        "train_positives": train_pos,
        "train_positives_config": int(clf_cfg["train_positives"]),
        "budget": budget,
        "n_features": len(spec.all),
        "counted": "before one-hot expansion",
    }
    split_info = {
        s: {
            "file": entry["splits"][s]["file"],
            "sha256": entry["splits"][s]["sha256"],
            "rows": n_rows,
            "positives": pos,
        }
        for s, n_rows, pos in (("train", len(tr.y), train_pos), ("val", len(va.y), val_pos))
    }
    metadata = {
        "module": "complication_intelligence",
        "complication": name,
        "dataset": dataset_name(cfg, name),
        "label": label,
        "exploratory": False,
        "version": _version(name, selected, cfg, entry),
        "model_type": selected,
        "estimator": type(sel.tuning.estimator.named_steps["clf"]).__name__,
        "hyperparameters": sel.tuning.best_params,
        "fixed_parameters": modelling["models"][selected].get("params") or {},
        "preregistered_rules": preregistered_rules(modelling),
        "selection": {"primary_metric": metric, "reason": reason},
        "calibration": {
            "method": cal.method,
            "rule": cal.rule,
            "cv_brier_train": cal.cv_brier,
        },
        "threshold": {
            "value": threshold,
            "rule": modelling["threshold"],
            "chosen_on": "validation",
            "categories": modelling["risk_categories"],
        },
        "validation_at_threshold": {
            "sensitivity": at_thr["recall"],
            "specificity": at_thr["specificity"],
            "ppv": at_thr["precision"],
            "npv": at_thr["npv"],
            "positive_rate": at_thr["positive_rate"],
        },
        "feature_budget": budget_info,
        "features": {"numeric": spec.numeric, "categorical": spec.categorical},
        "core_fields": list(clf_cfg["core_fields"]),
        # NHANES top-codes age (80 in 2011+, 85 in 1999-2004); the predictor caps age here.
        "age_top_code": float(train_df["RIDAGEYR"].max()),
        "forbidden": {
            "columns": list(data_cfg["forbidden"].get("columns", [])),
            "patterns": list(data_cfg["forbidden"].get("patterns", [])),
        },
        "training_data": {
            "splits_manifest": cfg["output"]["splits_manifest"],
            **split_info,
            "test": "not used in Phase 05 (evaluated in Phase 07)",
        },
        "cv_metrics_train": sel.tuning.cv,
        "validation_metrics": final,
        "bootstrap_ci": {
            "selected_calibrated": final_ci,
            **{f"candidate_{n}_uncalibrated": c.val_ci for n, c in candidates.items()},
        },
        "sensitivity_analyses": {
            k: {kk: v[kk] for kk in ("dropped", "cv_diff_mean", "val_diff", "val_reduced")}
            for k, v in sensitivity.items()
        },
        "subgroup_check": {
            **modelling["subgroups"],
            "max_auc_drop": modelling["subgroups"]["flag_auc_gap"],
            "race_column": race_col,
            "flagged": [f"{r['variable']}={r['group']}" for r in groups if r["flagged"]],
        },
        "concerns": concerns,
        "seed": seed,
        "libraries": library_versions(),
        "config": CONFIG_FILE,
        "disclaimer": DISCLAIMER,
    }
    return ClassifierResult(
        name=name,
        label=label,
        primary_metric=metric,
        n={"train": len(tr.y), "val": len(va.y), "train_pos": train_pos, "val_pos": val_pos},
        prevalence={"train": float(tr.y.mean()), "val": float(va.y.mean())},
        feature_budget=budget_info,
        candidates=candidates,
        selected=selected,
        selection_reason=reason,
        calibration=calibration,
        final=final,
        subgroups=groups,
        sensitivity=sensitivity,
        concerns=concerns,
        data_notes=_data_notes(va, spec.all, float(train_df["RIDAGEYR"].max())),
        metadata=metadata,
        model=cal.model,
        val_proba=p_after,
        y_val=va.y,
    )


def save_artifacts(
    name: str, model: Any, metadata: dict[str, Any], models_dir: Path, root: Path
) -> dict[str, Any]:
    """models/module_b/<name>/model.joblib (git-ignored) + metadata.json (committed)."""
    out = models_dir / name
    out.mkdir(parents=True, exist_ok=True)
    model_path = out / "model.joblib"
    joblib.dump(model, model_path)
    meta = dict(metadata)
    meta["model_file"] = model_path.resolve().relative_to(root.resolve()).as_posix()
    meta["model_sha256"] = sha256_file(model_path)
    meta["created_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    (out / "metadata.json").write_text(
        json.dumps(to_jsonable(meta), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return meta


def load_frames(
    name: str, cfg: dict[str, Any], root: Path, manifest: dict[str, Any]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """TRAIN and VALIDATION of one dataset (never TEST)."""
    return (
        load_split(name, "train", cfg, root, manifest),
        load_split(name, "val", cfg, root, manifest),
    )


def train_classifiers(
    cfg: dict[str, Any], root: Path, names: list[str] | None = None
) -> list[ClassifierResult]:
    manifest = load_manifest(cfg, root)
    models_dir = root / cfg["modelling"]["output"]["models_dir"]
    results = []
    for name in names or list(cfg["modelling"]["classifiers"]):
        train_df, val_df = load_frames(dataset_name(cfg, name), cfg, root, manifest)
        res = train_classifier(name, cfg, train_df, val_df, manifest)
        res.metadata = save_artifacts(name, res.model, res.metadata, models_dir, root)
        results.append(res)
    return results


__all__ = [
    "DISCLAIMER",
    "CandidateResult",
    "ClassifierResult",
    "load_frames",
    "preregistered_rules",
    "race_column",
    "save_artifacts",
    "subgroup_values",
    "subgroups",
    "train_classifier",
    "train_classifiers",
]
