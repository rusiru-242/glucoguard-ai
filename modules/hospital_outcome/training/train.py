"""Module C training: tune -> select -> calibrate -> operating points -> evaluate -> save.

TRAIN (tuning, fitting, calibration) and VALIDATION (comparison, operating points, bootstrap CIs,
subgroups, sensitivity analyses) only; every rule is the one pre-registered in
configs/module_c_training.yaml. All cross-validation, early-stopping splits and bootstraps are
grouped by patient. The test split is never loaded.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from modules.early_detection.training.calibration import CalibratedModel
from modules.early_detection.training.train import library_versions, to_jsonable
from modules.hospital_outcome.preprocessing.build import parse_ids_mapping
from modules.hospital_outcome.training.calibration import calibrate, operating_point
from modules.hospital_outcome.training.data import (
    LabelData,
    data_spec_config,
    feature_spec,
    first_encounters,
    label_data,
    load_data_config,
    load_manifest,
    load_split,
)
from modules.hospital_outcome.training.features import subgroup_values
from modules.hospital_outcome.training.importance import feature_importance
from modules.hospital_outcome.training.tiers import load_tier_config, tier_metadata
from modules.hospital_outcome.training.tuning import (
    TuningResult,
    build_pipeline,
    routing,
    select_model,
    tune,
)
from shared.evaluation.metrics import (
    bootstrap_ci,
    calibration_table,
    max_calibration_error,
    paired_bootstrap_diff,
    ranking_metrics,
)
from shared.utilities.download import sha256_file
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

DISCLAIMER = (
    "Research prototype - not a clinical decision tool. Estimates 30-day readmission risk from "
    "1999-2008 US hospital encounter data (ICD-9 era); it does not replace clinical judgement "
    "or discharge planning."
)
CONFIG_FILE = "configs/module_c_training.yaml"
LIBRARIES_EXTRA = ["catboost"]
PREREGISTERED_KEYS = [
    "primary_metric",
    "candidates",
    "tie_rule",
    "cv",
    "search",
    "operating_points",
    "risk_categories",
    "calibration",
    "bootstrap",
    "subgroups",
    "sensitivity_analyses",
]


@dataclass
class CandidateResult:
    name: str
    tuning: TuningResult
    apparent: dict[str, float]  # in-sample TRAIN metrics: overfitting check
    val: dict[str, float]
    val_ci: dict[str, dict[str, Any]]
    calibration_curve: list[dict[str, float]]
    max_calibration_error: float
    val_proba: np.ndarray = field(repr=False)


@dataclass
class ReadmissionResult:
    label: str
    primary_metric: str
    n: dict[str, int]
    prevalence: dict[str, float]
    candidates: dict[str, CandidateResult]
    selected: str
    selection_reason: str
    calibration: dict[str, Any]
    final: dict[str, Any]
    operating_points: dict[str, dict[str, Any]]
    subgroups: list[dict[str, Any]]
    sensitivity: dict[str, Any]
    importance: dict[str, Any]
    concerns: list[str]
    data_notes: dict[str, Any]
    run_time: dict[str, float]
    metadata: dict[str, Any]
    model: CalibratedModel = field(repr=False)
    val_proba: np.ndarray = field(repr=False)
    y_val: np.ndarray = field(repr=False)

    @property
    def stem(self) -> str:
        return self.label


def _boot(
    y: np.ndarray, p: np.ndarray, groups: np.ndarray, cfg: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    b = cfg["bootstrap"]
    return {
        m: bootstrap_ci(
            y, p, m, n=int(b["n"]), ci=float(b["ci"]), seed=int(cfg["seed"]), groups=groups
        )
        for m in ("roc_auc", "pr_auc")
    }


def _evaluate(
    name: str, t: TuningResult, tr: LabelData, va: LabelData, cfg: dict[str, Any]
) -> CandidateResult:
    p_val = t.estimator.predict_proba(va.X)[:, 1]
    p_tr = t.estimator.predict_proba(tr.X)[:, 1]
    curve = calibration_table(va.y, p_val, int(cfg["calibration"]["curve_bins"]))
    return CandidateResult(
        name=name,
        tuning=t,
        apparent=ranking_metrics(tr.y, p_tr),
        val=ranking_metrics(va.y, p_val),
        val_ci=_boot(va.y, p_val, va.groups, cfg),
        calibration_curve=curve,
        max_calibration_error=max_calibration_error(curve),
        val_proba=p_val,
    )


def subgroups(va: LabelData, p: np.ndarray, overall_auc: float, cfg: dict[str, Any]) -> list[dict]:
    """ROC-AUC by subgroup; flagged only if > ``flag_auc_gap`` below overall AND the subgroup has
    >= ``min_positives_to_flag`` positives (pre-registered)."""
    sg = cfg["subgroups"]
    gap, min_pos = float(sg["flag_auc_gap"]), int(sg["min_positives_to_flag"])
    rows = []
    for var in sg["columns"]:
        values = subgroup_values(va.frame, var)
        for g in sorted(values.unique()):
            m = (values == g).to_numpy()
            y, pg = va.y[m], p[m]
            pos = int(y.sum())
            met = ranking_metrics(y, pg)
            below = bool(np.isfinite(met["roc_auc"]) and met["roc_auc"] < overall_auc - gap)
            rows.append(
                {
                    "variable": var,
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


def _paired(
    y: np.ndarray, p_a: np.ndarray, p_b: np.ndarray, groups: np.ndarray, cfg: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    b = cfg["bootstrap"]
    return {
        m: paired_bootstrap_diff(
            y,
            p_a,
            p_b,
            m,
            n=int(b["n"]),
            ci=float(b["ci"]),
            seed=int(cfg["seed"]),
            groups=groups,
        )
        for m in ("roc_auc", "pr_auc")
    }


def _sensitivity_analyses(
    cfg: dict[str, Any],
    data_cfg: dict[str, Any],
    sel: CandidateResult,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    va: LabelData,
) -> dict[str, Any]:
    """Re-tune the selected model type under each variant; compare on VALIDATION with paired
    patient-bootstrap CIs (full - variant, uncalibrated). Never changes the selected model."""
    label, gcol = cfg["label"], cfg["group_column"]
    out: dict[str, Any] = {}
    for key, sa in (cfg.get("sensitivity_analyses") or {}).items():
        spec_cfg = data_spec_config(data_cfg, sa.get("drop"))
        spec = feature_spec(spec_cfg)
        tr_df = train_df
        if sa.get("train_filter") == "first_encounter":
            tr_df = first_encounters(train_df, gcol)
        tr_v = label_data(tr_df, spec, label, gcol)
        va_v = label_data(val_df, spec, label, gcol)
        log.info("sensitivity %s: re-tuning %s on %d rows", key, sel.name, len(tr_v.y))
        t = tune(sel.name, spec_cfg, cfg, tr_v.X, tr_v.y, tr_v.groups)
        p_var = t.estimator.predict_proba(va_v.X)[:, 1]
        res: dict[str, Any] = {
            "description": sa.get("description", ""),
            "model": sel.name,
            "train_rows": len(tr_v.y),
            "train_positives": int(tr_v.y.sum()),
            "features": spec.all,
            "cv_variant": t.cv,
            "cv_full": sel.tuning.cv,
            "val_variant": ranking_metrics(va.y, p_var),
            "val_variant_ci": _boot(va.y, p_var, va.groups, cfg),
            "val_full": sel.val,
            "val_diff": _paired(va.y, sel.val_proba, p_var, va.groups, cfg),
            "best_params_variant": t.best_params,
            "search_seconds": t.search_seconds,
            "note": "Reporting only; the selected model is unchanged.",
        }
        if sa.get("train_filter") == "first_encounter":
            first = (
                va.frame.groupby(gcol)["encounter_id"].transform("min") == va.frame["encounter_id"]
            )
            m = first.to_numpy()
            res["val_first_encounters"] = {
                "rows": int(m.sum()),
                "positives": int(va.y[m].sum()),
                "full": ranking_metrics(va.y[m], sel.val_proba[m]),
                "variant": ranking_metrics(va.y[m], p_var[m]),
                "diff": _paired(va.y[m], sel.val_proba[m], p_var[m], va.groups[m], cfg),
            }
        out[key] = res
    return out


def _concerns(
    sel: CandidateResult,
    calib: dict[str, Any],
    groups: list[dict[str, Any]],
    run_time: dict[str, float],
    cfg: dict[str, Any],
) -> list[str]:
    f = cfg["report_flags"]
    metric = cfg["primary_metric"]
    out = []
    cv_mean = sel.tuning.cv[metric]["mean"]
    if sel.apparent[metric] - cv_mean > float(f["train_cv_gap"]):
        out.append(
            f"overfitting: in-sample TRAIN {metric} {sel.apparent[metric]:.4f} vs CV mean "
            f"{cv_mean:.4f} (gap > {f['train_cv_gap']})"
        )
    if abs(cv_mean - sel.val[metric]) > float(f["cv_val_gap"]):
        out.append(
            f"CV vs validation gap in {metric}: CV mean {cv_mean:.4f}, validation "
            f"{sel.val[metric]:.4f} (> {f['cv_val_gap']})"
        )
    if calib["max_error_after"] > float(f["max_calibration_error"]):
        out.append(
            f"calibration: max |observed - predicted| on validation {calib['max_error_after']:.3f} "
            f"in a bin with n >= 50 (> {f['max_calibration_error']})"
        )
    for r in groups:
        if r["flagged"]:
            out.append(
                f"subgroup {r['variable']}={r['group']}: ROC-AUC {r['roc_auc']:.3f} is more than "
                f"{cfg['subgroups']['flag_auc_gap']} below overall "
                f"(n={r['n']}, positives={r['positives']})"
            )
    slow = {k: v for k, v in run_time.items() if k != "total" and v > 600}
    if slow:
        out.append(
            "run time: "
            + ", ".join(f"{k} {v / 60:.1f} min" for k, v in slow.items())
            + f" (total {run_time['total'] / 60:.1f} min)"
        )
    return out


def _data_notes(va: LabelData, tr: LabelData, spec_all: list[str]) -> dict[str, Any]:
    per_patient = va.frame.groupby("patient_nbr").size()
    return {
        "val_encounters": len(va.y),
        "val_patients": int(per_patient.size),
        "val_patients_multiple_encounters": int((per_patient > 1).sum()),
        "train_encounters": len(tr.y),
        "train_patients": int(np.unique(tr.groups).size),
        "missing_category_share_val": {
            c: float((va.frame[c].astype("string") == "Missing").mean())
            for c in spec_all
            if va.frame[c].dtype == object or str(va.frame[c].dtype) == "string"
        },
    }


def input_reference(
    train_df: pd.DataFrame,
    spec_all: list[str],
    categorical: list[str],
    data_cfg: dict[str, Any],
    root: Path,
) -> dict[str, Any]:
    """Allowed categories (TRAIN values), numeric ranges (TRAIN) and the IDS_mapping lookups the
    predictor needs to validate inputs and recognise death / hospice discharges."""
    cats = {
        c: sorted(str(v) for v in train_df[c].dropna().astype("string").unique())
        for c in categorical
    }
    numeric = [c for c in spec_all if c not in categorical]
    ranges = {
        c: {"min": float(train_df[c].min()), "max": float(train_df[c].max())} for c in numeric
    }
    ids_path = root / data_cfg["data"]["ids_mapping"]
    ids = parse_ids_mapping(ids_path.read_text(encoding="utf-8"))
    sections = sorted(set(data_cfg["id_mappings"].values()))
    ex = data_cfg["exclude_discharge"]
    return {
        "categories": cats,
        "numeric_ranges_train": ranges,
        "id_mappings": {
            s: {str(k): v for k, v in sorted(ids.get(s, {}).items())} for s in sections
        },
        "excluded_discharge": {
            "ids": [int(i) for i in ex["ids"]],
            "descriptions": [ids["discharge_disposition"][int(i)] for i in ex["ids"]],
            "keywords": list(ex["description_keywords"]),
        },
        "icd9_groups": data_cfg["icd9_groups"],
        "icd9_other": data_cfg.get("icd9_other", "other"),
    }


def _version(cfg: dict[str, Any], data_cfg: dict[str, Any], manifest: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "training": {k: v for k, v in cfg.items() if k != "output"},
            "data": {k: data_cfg[k] for k in ("features", "forbidden", "label", "split")},
            "train": manifest["splits"]["train"]["sha256"],
            "val": manifest["splits"]["val"]["sha256"],
        },
        sort_keys=True,
        default=str,
    )
    return f"module_c-{cfg['label']}-{hashlib.sha256(payload.encode()).hexdigest()[:10]}"


def train_readmission(
    cfg: dict[str, Any],
    data_cfg: dict[str, Any],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    manifest: dict[str, Any],
    root: Path,
) -> ReadmissionResult:
    label, gcol = cfg["label"], cfg["group_column"]
    metric = cfg["primary_metric"]
    seed = int(cfg["seed"])
    spec_cfg = data_spec_config(data_cfg)
    spec = feature_spec(spec_cfg)
    tr = label_data(train_df, spec, label, gcol)
    va = label_data(val_df, spec, label, gcol)
    log.info(
        "%s: train %d encounters / %d patients (%d positive), val %d encounters",
        label,
        len(tr.y),
        np.unique(tr.groups).size,
        int(tr.y.sum()),
        len(va.y),
    )
    start = time.perf_counter()
    candidates: dict[str, CandidateResult] = {}
    for name in cfg["candidates"]:
        log.info("tuning %s", name)
        t = tune(name, spec_cfg, cfg, tr.X, tr.y, tr.groups)
        candidates[name] = _evaluate(name, t, tr, va, cfg)
        log.info(
            "%s: CV %s %.4f +/- %.4f (%.0f s), val %.4f",
            name,
            metric,
            t.cv[metric]["mean"],
            t.cv[metric]["std"],
            t.search_seconds,
            candidates[name].val[metric],
        )

    selected, reason = select_model({n: c.tuning for n, c in candidates.items()}, cfg)
    sel = candidates[selected]
    with routing():
        unfitted = build_pipeline(selected, spec_cfg, cfg).set_params(
            **{f"clf__{k}": v for k, v in sel.tuning.best_params.items()}
        )
    t0 = time.perf_counter()
    cal = calibrate(sel.tuning.estimator, unfitted, tr.X, tr.y, tr.groups, cfg["calibration"], seed)
    calib_seconds = time.perf_counter() - t0
    model = cal.model
    p_before = model.predict_uncalibrated(va.X)
    p_after = model.predict_proba(va.X)[:, 1]
    bins = int(cfg["calibration"]["curve_bins"])
    tb, ta = calibration_table(va.y, p_before, bins), calibration_table(va.y, p_after, bins)
    before, after = ranking_metrics(va.y, p_before), ranking_metrics(va.y, p_after)
    calibration = {
        "method": cal.method,
        "rule": cal.rule,
        "cv_brier_train": cal.cv_brier,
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
    }
    ops = {k: operating_point(va.y, p_after, rule) for k, rule in cfg["operating_points"].items()}
    final_ci = _boot(va.y, p_after, va.groups, cfg)
    final = {"val": after, "val_ci": final_ci, "threshold": ops["primary"]["threshold"]}
    groups = subgroups(va, p_after, after["roc_auc"], cfg)
    t0 = time.perf_counter()
    sensitivity = _sensitivity_analyses(cfg, data_cfg, sel, train_df, val_df, va)
    sens_seconds = time.perf_counter() - t0
    run_time = {n: c.tuning.search_seconds for n, c in candidates.items()}
    run_time["calibration"] = calib_seconds
    run_time["sensitivity_analyses"] = sens_seconds
    run_time["total"] = time.perf_counter() - start
    importance = feature_importance(sel.tuning.estimator, spec.all)
    concerns = _concerns(sel, calibration, groups, run_time, cfg)

    ref = input_reference(train_df, spec.all, spec.categorical, data_cfg, root)
    split_info = {
        s: {
            "file": manifest["splits"][s]["file"],
            "sha256": manifest["splits"][s]["sha256"],
            "rows": len(d.y),
            "patients": int(np.unique(d.groups).size),
            "positives": int(d.y.sum()),
        }
        for s, d in (("train", tr), ("val", va))
    }
    op_meta = {
        k: {
            "threshold": v["threshold"],
            "rule": v["rule"],
            "chosen_on": "validation",
            "validation": {
                "sensitivity": v["metrics"]["recall"],
                "specificity": v["metrics"]["specificity"],
                "ppv": v["metrics"]["precision"],
                "npv": v["metrics"]["npv"],
                "flagged_share": v["metrics"]["positive_rate"],
                "lift": v["metrics"]["lift"],
            },
        }
        for k, v in ops.items()
    }
    metadata = {
        "module": "hospital_outcome",
        "label": label,
        "label_definition": 'readmitted == "<30" (30-day readmission); ">30" and "NO" -> 0',
        "version": _version(cfg, data_cfg, manifest),
        "model_type": selected,
        "estimator": type(sel.tuning.estimator.named_steps["clf"]).__name__,
        "preprocessing": cfg["models"][selected]["preprocessing"],
        "hyperparameters": sel.tuning.best_params,
        "fixed_parameters": cfg["models"][selected].get("params") or {},
        "preregistered_rules": {k: cfg[k] for k in PREREGISTERED_KEYS},
        "selection": {"primary_metric": metric, "reason": reason},
        "calibration": {"method": cal.method, "rule": cal.rule, "cv_brier_train": cal.cv_brier},
        "threshold": {
            "value": ops["primary"]["threshold"],
            "rule": cfg["operating_points"]["primary"],
            "chosen_on": "validation",
            "categories": cfg["risk_categories"],
        },
        "operating_points": op_meta,
        "risk_tiers": tier_metadata(load_tier_config(), va.y, p_after, ops),
        "features": {"numeric": spec.numeric, "categorical": spec.categorical},
        "forbidden": {
            "columns": list(data_cfg["forbidden"].get("columns", [])),
            "patterns": list(data_cfg["forbidden"].get("patterns", [])),
        },
        "group_column": gcol,
        "input_reference": ref,
        "training_data": {
            "splits_manifest": data_cfg["output"]["splits_manifest"],
            "first_encounter_only": bool(manifest.get("first_encounter_only", False)),
            **split_info,
            "test": "not used in Phase 06 (evaluated in Phase 07)",
        },
        "cv_metrics_train": sel.tuning.cv,
        "validation_metrics": {**final, "operating_points": ops},
        "bootstrap_ci": {
            "resample": "patient",
            "selected_calibrated": final_ci,
            **{f"candidate_{n}_uncalibrated": c.val_ci for n, c in candidates.items()},
        },
        "sensitivity_analyses": {
            k: {kk: v[kk] for kk in ("description", "val_diff", "val_variant")}
            for k, v in sensitivity.items()
        },
        "subgroup_check": {
            **cfg["subgroups"],
            "max_auc_drop": cfg["subgroups"]["flag_auc_gap"],
            "flagged": [f"{r['variable']}={r['group']}" for r in groups if r["flagged"]],
        },
        "feature_importance_preview": importance["by_feature"][:15],
        "concerns": concerns,
        "seed": seed,
        "libraries": {**library_versions(), **_extra_versions()},
        "config": CONFIG_FILE,
        "disclaimer": DISCLAIMER,
    }
    return ReadmissionResult(
        label=label,
        primary_metric=metric,
        n={
            "train": len(tr.y),
            "val": len(va.y),
            "train_pos": int(tr.y.sum()),
            "val_pos": int(va.y.sum()),
            "train_patients": split_info["train"]["patients"],
            "val_patients": split_info["val"]["patients"],
        },
        prevalence={"train": float(tr.y.mean()), "val": float(va.y.mean())},
        candidates=candidates,
        selected=selected,
        selection_reason=reason,
        calibration=calibration,
        final=final,
        operating_points=ops,
        subgroups=groups,
        sensitivity=sensitivity,
        importance=importance,
        concerns=concerns,
        data_notes=_data_notes(va, tr, spec.all),
        run_time=run_time,
        metadata=metadata,
        model=model,
        val_proba=p_after,
        y_val=va.y,
    )


def _extra_versions() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    out = {}
    for lib in LIBRARIES_EXTRA:
        try:
            out[lib] = version(lib)
        except PackageNotFoundError:
            out[lib] = "not installed"
    return out


def save_artifacts(result: ReadmissionResult, models_dir: Path, root: Path) -> dict[str, Any]:
    """models/module_c/<label>/model.joblib (git-ignored) + metadata.json (committed)."""
    out = models_dir / result.label
    out.mkdir(parents=True, exist_ok=True)
    path = out / "model.joblib"
    joblib.dump(result.model, path)
    meta = dict(result.metadata)
    meta["model_file"] = path.resolve().relative_to(root.resolve()).as_posix()
    meta["model_sha256"] = sha256_file(path)
    meta["created_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    (out / "metadata.json").write_text(
        json.dumps(to_jsonable(meta), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return meta


def load_inputs(
    cfg: dict[str, Any], root: Path
) -> tuple[dict[str, Any], dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Data config, manifest, TRAIN and VALIDATION (never TEST)."""
    data_cfg = load_data_config(cfg)
    manifest = load_manifest(data_cfg, root)
    return (
        data_cfg,
        manifest,
        load_split("train", data_cfg, root, manifest),
        load_split("val", data_cfg, root, manifest),
    )


def train_all(cfg: dict[str, Any], root: Path) -> ReadmissionResult:
    data_cfg, manifest, train_df, val_df = load_inputs(cfg, root)
    res = train_readmission(cfg, data_cfg, train_df, val_df, manifest, root)
    res.metadata = save_artifacts(res, root / cfg["output"]["models_dir"], root)
    return res


__all__ = [
    "DISCLAIMER",
    "CandidateResult",
    "ReadmissionResult",
    "input_reference",
    "load_inputs",
    "save_artifacts",
    "subgroups",
    "train_all",
    "train_readmission",
]
