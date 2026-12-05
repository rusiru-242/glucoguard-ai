"""Module B on the held-out test splits (Phase 07, configs/evaluation_plan.yaml).

NHANES 2017-2018 for kidney, cardiovascular and eye; the stratified 1999-2004 split for
neuropathy. Saved models are loaded (hash checked), never retrained, and scored at their stored
validation thresholds. Non-selected candidates are refitted on TRAIN from their stored best
hyperparameters (secondary). The no-BP variants are separate pre-registered saved models. The
CV-mortality Cox model is EXPLORATORY (C-index only).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from modules.complication_intelligence.cardiovascular.survival.model import bootstrap_c_index
from modules.complication_intelligence.training.data import (
    classifier_data_config,
    dataset_name,
    feature_spec,
    label_data,
    load_manifest,
    load_module_config,
    load_split,
)
from modules.complication_intelligence.training.train import race_column, subgroup_values
from modules.complication_intelligence.training.tuning import build_pipeline
from modules.early_detection.evaluation.evaluate import bp_method_table
from shared.evaluation.evaluate import compare_paired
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


class _Frames:
    """TRAIN / VALIDATION via the Phase 05 loaders, TEST via the session; read once each."""

    def __init__(self, cfg: dict[str, Any], root: Path, session: EvaluationSession) -> None:
        self.cfg, self.root, self.session = cfg, root, session
        self.manifest = load_manifest(cfg, root)
        self._cache: dict[tuple[str, str], pd.DataFrame] = {}

    def get(self, dataset: str, split: str) -> pd.DataFrame:
        key = (dataset, split)
        if key not in self._cache:
            if split == "test":
                e = self.manifest["complications"][dataset]["splits"]["test"]
                df = self.session.read_test_split(self.root / e["file"], e["sha256"])
            else:
                df = load_split(dataset, split, self.cfg, self.root, self.manifest)
            self._cache[key] = df
        return self._cache[key]


def _load(root: Path, models_dir: str, name: str, session: EvaluationSession) -> Any:
    mdir = root / models_dir / name
    meta = json.loads((mdir / "metadata.json").read_text(encoding="utf-8"))
    path = mdir / "model.joblib"
    session.check_model(path, meta["model_sha256"])
    return joblib.load(path), meta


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


def bp_shift(frames: _Frames, plan: dict[str, Any]) -> dict[str, Any]:
    cfg = plan["module_b"]["extras"]["bp_method_shift"]
    out: dict[str, Any] = {"why": cfg["why"], "datasets": {}}
    for ds in cfg["datasets"]:
        tr, te = frames.get(ds, "train"), frames.get(ds, "test")
        out["datasets"][ds] = {
            "bp_method": bp_method_table({"train": tr, "test": te}),
            "variables": {
                v: {"train": _distribution(tr[v]), "test": _distribution(te[v])}
                for v in cfg["distributions"]
            },
        }
    return out


def _classifier(
    name: str,
    role: str,
    note: str | None,
    cfg: dict[str, Any],
    frames: _Frames,
    plan: dict[str, Any],
    root: Path,
    session: EvaluationSession,
    vm_all: dict[str, Any],
    with_candidates: bool,
) -> tuple[dict[str, Any], np.ndarray]:
    modelling = cfg["modelling"]
    clf_cfg = modelling["classifiers"][name]
    ds = dataset_name(cfg, name)
    data_cfg = classifier_data_config(cfg, name)
    spec = feature_spec(data_cfg)
    label = clf_cfg["label"]
    model, meta = _load(root, modelling["output"]["models_dir"], name, session)
    tr = label_data(frames.get(ds, "train"), spec, label)
    va = label_data(frames.get(ds, "val"), spec, label)
    te = label_data(frames.get(ds, "test"), spec, label)
    p_val = model.predict_proba(va.X)[:, 1]
    rep = check_reproduced(
        meta["validation_metrics"]["val"]["roc_auc"],
        ranking_metrics(va.y, p_val)["roc_auc"],
        f"module B {name}",
        SELECTED_TOLERANCE,
        strict=True,
    )
    p_test = model.predict_proba(te.X)[:, 1]
    race_col = race_column(spec.categorical)
    subgroups = {v: subgroup_values(te.frame, v, race_col) for v in plan["module_b"]["subgroups"]}
    block = selected_block(
        y_val=va.y,
        p_val=p_val,
        y_test=te.y,
        p_test=p_test,
        thresholds={"primary": float(meta["threshold"]["value"])},
        plan=plan,
        subgroups=subgroups,
        frame_test=te.frame,
        numeric=spec.numeric,
        categorical=spec.categorical,
    )
    result: dict[str, Any] = {
        "id": f"module_b.{name}",
        "module": "B",
        "name": name,
        "label": label,
        "dataset": ds,
        "role": role,
        "note": note,
        "selected_model": meta["model_type"],
        "calibration_method": meta["calibration"]["method"],
        "version": meta["version"],
        "primary_metric": "roc_auc",
        "features": spec.all,
        "race_column": race_col,
        "validation_reproduced": rep,
        "validation_stored": {
            k: meta["validation_metrics"]["val"][k] for k in ("roc_auc", "pr_auc", "brier")
        },
        "test_cycles": sorted(te.frame["cycle"].astype(str).unique()),
        **block,
    }
    if with_candidates and name in vm_all:
        out = []
        vm = vm_all[name]
        for cand, c in vm["candidates"].items():
            if cand == meta["model_type"]:
                pv, pt = model.predict_uncalibrated(va.X), model.predict_uncalibrated(te.X)
            else:
                log.info("module B %s: refitting candidate %s on TRAIN", name, cand)
                pipe = build_pipeline(cand, data_cfg, modelling)
                pipe.set_params(**{f"clf__{k}": v for k, v in c["best_params"].items()})
                pipe.fit(tr.X, tr.y)
                pv, pt = pipe.predict_proba(va.X)[:, 1], pipe.predict_proba(te.X)[:, 1]
            out.append(
                Candidate(
                    name=cand,
                    cv_mean=float(c["cv"]["roc_auc"]["mean"]),
                    val_stored=float(
                        vm["calibration"]["val_roc_auc_before"]
                        if cand == meta["model_type"]
                        else c["val"]["roc_auc"]
                    ),  # selected: the deployed base (e.g. survey-weighted refit)
                    p_val=np.asarray(pv, dtype=float),
                    p_test=np.asarray(pt, dtype=float),
                    refitted=cand != meta["model_type"],
                )
            )
        result["secondary"] = candidates_block(out, meta["model_type"], va.y, te.y, plan)
        result["secondary"]["primary_metric_for_best_alternative"] = "roc_auc"
    return result, p_test


def _survival(
    cfg: dict[str, Any],
    frames: _Frames,
    plan: dict[str, Any],
    root: Path,
    session: EvaluationSession,
) -> dict[str, Any]:
    s_cfg = cfg["modelling"]["survival"]
    model, meta = _load(root, cfg["modelling"]["output"]["models_dir"], s_cfg["dataset"], session)
    df = frames.get(s_cfg["dataset"], "test")
    keep = df[s_cfg["time"]].notna() & df[s_cfg["event"]].notna() & (df[s_cfg["time"]] > 0)
    df = df.loc[keep].reset_index(drop=True)
    b = plan["bootstrap"]
    events = int(df[s_cfg["event"]].sum())
    out: dict[str, Any] = {
        "id": "module_b.cardiovascular_survival",
        "status": "EXPLORATORY - not used for any claim",
        "n": int(len(df)),
        "events": events,
        "followup_months": _distribution(df[s_cfg["time"]]),
        "validation_c_index_stored": meta["validation_metrics"]["c_index"],
        "horizon_calibration": plan["module_b"]["extras"]["survival_exploratory"][
            "horizon_calibration"
        ],
    }
    if events == 0:
        out["c_index"] = None
        out["note"] = "no events on test: C-index not estimable"
        return out
    out["c_index"] = bootstrap_c_index(
        model,
        df,
        s_cfg["time"],
        s_cfg["event"],
        int(b["n"]),
        float(b["ci"]),
        int(plan["seed"]),
    )
    return out


def evaluate_module_b(
    plan: dict[str, Any],
    root: Path,
    session: EvaluationSession,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = cfg if cfg is not None else load_module_config()
    frames = _Frames(cfg, root, session)
    out_cfg = cfg["modelling"]["output"]
    vm_all = json.loads((root / out_cfg["metrics_json"]).read_text(encoding="utf-8"))
    pb = plan["module_b"]

    models: dict[str, Any] = {}
    test_proba: dict[str, np.ndarray] = {}
    for item in pb["primary"]:
        name = item["classifier"]
        models[name], test_proba[name] = _classifier(
            name, item["role"], item.get("note"), cfg, frames, plan, root, session, vm_all, True
        )

    nobp = pb["extras"]["bp_method_shift"]["no_bp_variants"]
    variants: dict[str, Any] = {}
    for name in nobp["classifiers"]:
        res, p = _classifier(
            name, "no_bp_variant", None, cfg, frames, plan, root, session, vm_all, False
        )
        parent = "kidney_reduced" if name.startswith("kidney") else "cardiovascular"
        ds = dataset_name(cfg, name)
        y = label_data(
            frames.get(ds, "test"),
            feature_spec(classifier_data_config(cfg, name)),
            cfg["modelling"]["classifiers"][name]["label"],
        ).y
        res["parent"] = parent
        res["paired_parent_minus_variant"] = {
            "probabilities": "calibrated (both)",
            "difference": compare_paired(y, test_proba[parent], p, plan),
            "use": "reported only; never used to switch models",
        }
        variants[name] = res

    return {
        "module": "B",
        "title": "Module B - complications (NHANES 2017-2018 test cycle; neuropathy 1999-2004)",
        "models": models,
        "no_bp_variants": variants,
        "extras": {
            "bp_method_shift": bp_shift(frames, plan),
            "survival_exploratory": _survival(cfg, frames, plan, root, session),
        },
    }


__all__ = ["bp_shift", "evaluate_module_b"]
