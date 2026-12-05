"""Phase 08 global explanations for every selected model (VALIDATION only).

Called by scripts/explain_models.py. For each model in configs/xai.yaml:

1. load the model (hash-checked) and its TRAIN background (built if missing);
2. SHAP on VALIDATION rows (Module C: a fixed seeded subsample, see the config);
3. permutation importance on every VALIDATION row, standardised coefficients (LR), rank
   agreement and the large disagreements with their context;
4. subgroup view for the Phase 07 flagged subgroups;
5. figures + ``global_importance.json`` in ``reports/xai/<model id>/``;
6. one high- and one low-estimate VALIDATION example explanation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from shared.evaluation.dashboard import clean
from shared.explainability.background import (
    JSON_NAME,
    build_background,
    load_background,
    model_features,
)
from shared.explainability.data import load_split
from shared.explainability.display import FeatureDisplay
from shared.explainability.explainer import ModelBundle, ModelExplainer
from shared.explainability.figures import global_figures
from shared.explainability.global_summary import (
    Subgroup,
    disagreements,
    mean_abs_shap,
    mean_shap,
    permutation_importance,
    rank_agreement,
    ranks,
    related_features,
    standardised_coefficients,
    subgroup_view,
)
from shared.explainability.patient import patient_explanation
from shared.utilities.download import sha256_file
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)
RACE_COLUMNS = ("RIDRETH3", "RIDRETH1")
FIGURE_TOP = 15


class ModelIntegrityError(RuntimeError):
    """The model file does not match its metadata."""


def load_bundle(
    model_dir: Path, root: Path, cfg: dict[str, Any], rebuild: bool = False
) -> ModelBundle:
    meta = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    path = model_dir / "model.joblib"
    if sha256_file(path) != meta["model_sha256"]:
        raise ModelIntegrityError(f"{path} does not match metadata.json")
    if rebuild or not (model_dir / JSON_NAME).exists():
        bg = build_background(model_dir, root, cfg["background"]["max_rows"], cfg["seed"])
    else:
        bg = load_background(model_dir, root)
    return ModelBundle(joblib.load(path), meta, bg)


def _missing_share(X: pd.DataFrame) -> dict[str, float]:
    out = {}
    for c in X.columns:
        s = X[c]
        miss = s.isna()
        if s.dtype == object or str(s.dtype) in {"string", "category"}:
            miss = miss | s.astype("string").eq("Missing").fillna(False)
        out[c] = float(miss.mean())
    return out


def _flag_mask(flag: str, X: pd.DataFrame) -> np.ndarray | None:
    """Phase 07 subgroup string (e.g. ``age_group=40-59``) -> row mask on the model's inputs."""
    var, _, group = flag.partition("=")
    if var == "age_group" and "RIDAGEYR" in X:
        age = X["RIDAGEYR"].astype(float)
        if group.endswith("+"):
            return (age >= float(group[:-1])).to_numpy()
        lo, hi = (float(v) for v in group.split("-"))
        return ((age >= lo) & (age < hi + 1)).to_numpy()
    if var in ("race", *RACE_COLUMNS):
        col = next((c for c in RACE_COLUMNS if c in X), None)
        return None if col is None else X[col].astype("string").eq(group).fillna(False).to_numpy()
    if var == "age_band" and "age_ordinal" in X:
        m = re.match(r"\[(\d+)-", group)
        return (
            None if not m else (X["age_ordinal"].astype(float) == int(m.group(1)) // 10).to_numpy()
        )
    return None


def _definition_mask(sg: dict[str, Any], X: pd.DataFrame) -> np.ndarray | None:
    nh, uci = sg.get("nhanes"), sg.get("uci")
    if nh and "RIDAGEYR" in X and "column" in nh:
        return (X[nh["column"]].astype(float) >= float(nh["min"])).to_numpy()
    if nh and "race" in nh:
        return _flag_mask(f"race={nh['race']}", X)
    if uci and uci["column"] in X:
        return (X[uci["column"]].astype(float) == float(uci["equals"])).to_numpy()
    return None


_FLAG_FOR_KEY = {
    "age_60_plus": "age_group=60+",
    "nh_black": "=nh_black",
    "mexican_american": "=mexican_american",
    "age_90_100": "age_band=[90-100)",
}


def subgroups_for(X: pd.DataFrame, cfg: dict[str, Any], flags: list[str]) -> list[Subgroup]:
    """The configured subgroups that exist for this model, plus any other Phase 07 flag."""
    out = []
    covered: set[str] = set()
    for sg in cfg["subgroups"]:
        mask = _definition_mask(sg, X)
        if mask is None:
            continue
        pattern = _FLAG_FOR_KEY.get(sg["key"], "")
        hit = [
            f for f in flags if f == pattern or (pattern.startswith("=") and f.endswith(pattern))
        ]
        covered |= set(hit)
        out.append(Subgroup(sg["key"], sg["label"], mask, bool(hit)))
    for f in flags:
        if f in covered:
            continue
        mask = _flag_mask(f, X)
        if mask is not None:
            out.append(Subgroup(f, f"{f} (Phase 07 flag)", mask, True))
    return out


def phase07_flags(root: Path) -> dict[str, list[str]]:
    path = root / "reports" / "evaluation" / "dashboard" / "index.json"
    if not path.exists():
        return {}
    index = json.loads(path.read_text(encoding="utf-8"))
    return {m["id"]: list(m["flagged_subgroups"]) for m in index["models"]}


def _rows(n: int, max_rows: int | None, seed: int) -> np.ndarray:
    if max_rows is None or n <= max_rows:
        return np.arange(n)
    return np.sort(np.random.default_rng(seed).choice(n, max_rows, replace=False))


def explain_model(
    entry: dict[str, Any],
    cfg: dict[str, Any],
    root: Path,
    display: FeatureDisplay,
    out_root: Path,
    flags: dict[str, list[str]],
    png: bool = True,
    rebuild_background: bool = False,
) -> dict[str, Any]:
    model_dir = root / entry["dir"]
    bundle = load_bundle(model_dir, root, cfg, rebuild_background)
    meta = bundle.metadata
    features = model_features(meta)
    numeric = set(meta["features"]["numeric"])
    explainer = ModelExplainer(
        bundle.model, features, bundle.background, cfg["additivity_tolerance"]
    )
    bundle.explainer = explainer
    seed = int(cfg["seed"])

    va = load_split(meta, "val", root)
    y = va[meta["label"]].astype(int).to_numpy()
    X = va[features]
    pos = _rows(len(X), cfg["global"]["max_rows"].get(entry["module"]), seed)
    expl = explainer.explain(X.iloc[pos])
    log.info(
        "%s: SHAP on %d validation rows, max additivity gap %.1e",
        entry["id"],
        len(pos),
        expl.meta["max_additivity_gap"],
    )

    imp = mean_abs_shap(expl)
    shap_rank = ranks(imp)
    perm_cfg = cfg["global"]["permutation"]
    base_auc, perm = permutation_importance(
        lambda d: bundle.model.base.predict_proba(d)[:, 1],
        X,
        y,
        features,
        int(perm_cfg["n_repeats"]),
        seed,
    )
    perm_scores = {f: perm[f]["mean"] for f in features}
    perm_rank = ranks(perm_scores)
    coefs = standardised_coefficients(explainer, X)
    coef_rank = ranks(coefs) if coefs else None
    related = related_features(X, sorted(numeric), cfg.get("derived_features") or {})
    missing = _missing_share(X)
    gap, top = int(cfg["global"]["big_disagreement_rank_gap"]), int(cfg["global"]["table_top"])

    groups = subgroups_for(expl.X, cfg, flags.get(entry["id"], []))
    order = sorted(features, key=lambda f: shap_rank[f])
    means = mean_shap(expl)
    result: dict[str, Any] = {
        "model_id": entry["id"],
        "module": entry["module"],
        "role": entry["role"],
        "label": meta["label"],
        "model_version": meta["version"],
        "classifier": type(explainer.clf).__name__,
        "explainer": explainer.kind,
        "explained_output": explainer.output_space,
        "background_rows": explainer.background_rows,
        "validation_rows": len(X),
        "shap_rows": len(pos),
        "base_value": explainer.base_value,
        "max_additivity_gap": expl.meta["max_additivity_gap"],
        "validation_file_sha256": meta["training_data"]["val"].get("sha256"),
        "permutation": {
            "scoring": perm_cfg["scoring"],
            "n_repeats": perm_cfg["n_repeats"],
            "baseline_roc_auc": base_auc,
            "model": "base (uncalibrated)",
        },
        "features": [
            {
                "feature": f,
                "name": display.name(f),
                "mean_abs_shap": imp[f],
                "mean_shap": means[f],
                "rank": shap_rank[f],
                "permutation_mean": perm[f]["mean"],
                "permutation_std": perm[f]["std"],
                "permutation_rank": perm_rank[f],
                "std_coef": coefs[f] if coefs else None,
                "std_coef_rank": coef_rank[f] if coef_rank else None,
                "missing_share": missing[f],
            }
            for f in order
        ],
        "agreement": {
            "shap_vs_permutation": rank_agreement(imp, perm_scores),
            "shap_vs_std_coef": rank_agreement(imp, coefs) if coefs else None,
        },
        "disagreements": {
            "permutation": disagreements(
                shap_rank, perm_rank, "permutation", gap, top, related, missing, perm
            ),
            "std_coef": (
                disagreements(shap_rank, coef_rank, "std_coef", gap, top, related, missing)
                if coef_rank
                else []
            ),
        },
        "subgroups": subgroup_view(expl, groups, imp),
    }

    out_dir = out_root / entry["id"]
    title = entry["id"]
    result["figures"] = global_figures(
        expl,
        order[:FIGURE_TOP],
        display,
        title,
        numeric,
        out_dir,
        int(cfg["global"]["dependence_top"]),
        seed,
        png,
    )
    result["examples"] = examples(bundle, explainer, X, display, entry, cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "global_importance.json").write_text(
        json.dumps(clean(result), indent=1) + "\n", encoding="utf-8"
    )
    return result


def refresh_examples(
    entry: dict[str, Any],
    cfg: dict[str, Any],
    root: Path,
    display: FeatureDisplay,
    out_root: Path,
) -> dict[str, Any]:
    """Rewrite only the patient examples in an existing global_importance.json.

    The global summaries are left as they are; the examples are recomputed from the same
    VALIDATION rows and the saved TRAIN background.
    """
    path = out_root / entry["id"] / "global_importance.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    bundle = load_bundle(root / entry["dir"], root, cfg)
    meta = bundle.metadata
    features = model_features(meta)
    explainer = ModelExplainer(
        bundle.model, features, bundle.background, cfg["additivity_tolerance"]
    )
    X = load_split(meta, "val", root)[features]
    result["examples"] = clean(examples(bundle, explainer, X, display, entry, cfg))
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return result


def examples(
    bundle: ModelBundle,
    explainer: ModelExplainer,
    X: pd.DataFrame,
    display: FeatureDisplay,
    entry: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Explanations of the VALIDATION rows nearest the configured high / low quantiles."""
    p = bundle.model.predict_proba(X)[:, 1]
    out = {}
    for name, q in cfg["patient"]["example_quantiles"].items():
        target = float(np.quantile(p, q))
        i = int(np.argmin(np.abs(p - target)))
        e = explainer.explain(X.iloc[[i]])
        block = patient_explanation(
            e,
            0,
            display,
            entry["id"],
            bundle.metadata["version"],
            bundle.metadata["label"],
            int(cfg["patient"]["top_k"]),
            explainer.background_rows,
        )
        out[name] = {"quantile": q, "validation_row": i, "explanation": block}
    return out


def survival_coefficients(
    root: Path, cfg: dict[str, Any], display: FeatureDisplay
) -> dict[str, Any]:
    """Exploratory Cox model: coefficients and hazard ratios from its metadata (no SHAP)."""
    meta = json.loads((root / cfg["survival"]["dir"] / "metadata.json").read_text(encoding="utf-8"))
    names = {
        "male": "Male sex",
        "cvd_history": "History of cardiovascular disease",
        "current_smoker": "Current smoking",
        "insulin_treated": "Treated with insulin",
    }
    rows = []
    for c in meta["coefficients"]:
        p = c["predictor"]
        rows.append({**c, "name": names.get(p) or display.name(p)})
    return {
        "model_id": cfg["survival"]["id"],
        "model_version": meta["version"],
        "status": "exploratory",
        "events_train": meta["events"]["train"],
        "coefficients": rows,
        "note": "hazard ratio per SD of the predictor (standardised inputs), from training",
    }


__all__ = [
    "refresh_examples",
    "explain_model",
    "load_bundle",
    "phase07_flags",
    "subgroups_for",
    "survival_coefficients",
]
