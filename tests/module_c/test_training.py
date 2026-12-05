"""Module C training: patient grouping, forbidden features, pre-registered rules, determinism."""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from modules.hospital_outcome.training.calibration import grouped_folds, top_fraction_threshold
from modules.hospital_outcome.training.data import (
    data_spec_config,
    feature_spec,
    first_encounters,
    label_data,
    load_data_config,
    load_manifest,
    load_split,
    load_training_config,
)
from modules.hospital_outcome.training.estimators import GroupedEarlyStoppedGBM, inner_split
from modules.hospital_outcome.training.features import build_model_preprocessor
from modules.hospital_outcome.training.train import train_all
from modules.hospital_outcome.training.tuning import cv_splitter, routing, select_model, tune
from shared.data_processing.features import LeakageError
from shared.evaluation.metrics import bootstrap_ci
from tests.module_c.conftest import small_config

# The rules committed in `docs(module-c): pre-register model selection rules`.
PREREGISTERED = {
    "primary_metric": "roc_auc",
    "candidates": ["logistic_regression", "random_forest", "lightgbm", "xgboost", "catboost"],
    "tie_rule": {
        "within_se": 1.0,
        "simplicity_order": [
            "logistic_regression",
            "random_forest",
            "lightgbm",
            "xgboost",
            "catboost",
        ],
    },
    "cv": {"method": "stratified_group_kfold", "n_splits": 5, "shuffle": True},
    "operating_points": {
        "primary": {"rule": "min_sensitivity", "target": 0.80},
        "capacity": {"rule": "top_fraction", "fraction": 0.20},
    },
    "prefer_sigmoid_below": 0.001,
}


def _train(project: Path) -> Any:
    cfg = load_data_config(load_training_config())
    man = load_manifest(cfg, project)
    df = load_split("train", cfg, project, man)
    spec = feature_spec(data_spec_config(cfg))
    return label_data(df, spec, "readmit_30d", "patient_nbr")


def test_config_holds_the_preregistered_rules() -> None:
    cfg = load_training_config()
    for key in ("primary_metric", "candidates", "tie_rule", "cv", "operating_points"):
        assert cfg[key] == PREREGISTERED[key], key
    assert cfg["calibration"]["prefer_sigmoid_below"] == PREREGISTERED["prefer_sigmoid_below"]
    assert cfg["bootstrap"]["resample"] == "patient"


def test_forbidden_inputs_are_refused() -> None:
    cfg = load_data_config(load_training_config())
    for col in ("readmitted", "readmit_30d", "encounter_id", "patient_nbr"):
        bad = copy.deepcopy(cfg)
        bad["features"]["numeric"].append(col)
        with pytest.raises(LeakageError):
            feature_spec(data_spec_config(bad))


def test_forbidden_inputs_never_reach_the_model(trained: Any) -> None:
    _, _, r = trained
    used = [str(c) for c in r.model.base.named_steps["prep"].feature_names_in_]
    spec = feature_spec(data_spec_config(load_data_config(load_training_config())))
    assert used == spec.all
    assert not {"patient_nbr", "encounter_id", "readmitted", "readmit_30d"} & set(used)


def test_no_patient_overlap_inside_cv_folds(project: Path) -> None:
    d = _train(project)
    cfg = load_training_config()
    for splitter in (cv_splitter(cfg), grouped_folds(5, 42)):
        for fit_idx, ev_idx in splitter.split(d.X, d.y, d.groups):
            assert not set(d.groups[fit_idx]) & set(d.groups[ev_idx])
    fit_idx, es_idx = inner_split(d.y, d.groups, 0.15, 42)
    assert not set(d.groups[fit_idx]) & set(d.groups[es_idx])
    assert len(es_idx) > 0 and d.y[es_idx].sum() > 0


def test_groups_reach_the_boosted_models_inner_split(project: Path) -> None:
    """Through tune(): each fold's fit receives that fold's patient ids (metadata routing)."""
    d = _train(project)
    seen: list[int] = []
    real = GroupedEarlyStoppedGBM.fit

    def spy(self: Any, X: Any, y: Any, groups: Any = None) -> Any:
        assert groups is not None
        seen.append(len(groups))
        return real(self, X, y, groups)

    cfg = small_config(["lightgbm"])
    spec_cfg = data_spec_config(load_data_config(cfg))
    GroupedEarlyStoppedGBM.fit = spy  # type: ignore[method-assign]
    try:
        tune("lightgbm", spec_cfg, cfg, d.X, d.y, d.groups)
    finally:
        GroupedEarlyStoppedGBM.fit = real  # type: ignore[method-assign]
    assert len(seen) == cfg["cv"]["n_splits"] + 1  # folds + refit
    assert seen[-1] == len(d.y)


def test_catboost_uses_native_categoricals(project: Path) -> None:
    d = _train(project)
    spec_cfg = data_spec_config(load_data_config(load_training_config()))
    with routing():
        prep = build_model_preprocessor("catboost_native", spec_cfg)
    Xt = prep.fit_transform(d.X)
    est = GroupedEarlyStoppedGBM(library="catboost", n_estimators=20).fit(Xt, d.y, d.groups)
    cats = est.model_.get_cat_feature_indices()
    assert [Xt.columns[i] for i in cats] == spec_cfg["features"]["categorical"]


def _fake(means: dict[str, float], sd: float) -> dict[str, Any]:
    return {n: SimpleNamespace(cv={"roc_auc": {"mean": m, "std": sd}}) for n, m in means.items()}


def test_selection_uses_the_preregistered_one_se_rule() -> None:
    cfg = load_training_config()
    se = 0.01 / np.sqrt(5)  # SD 0.01 over 5 folds -> SE 0.00447
    means = {
        "logistic_regression": 0.66,
        "random_forest": 0.664,
        "lightgbm": 0.6665,
        "xgboost": 0.667,
        "catboost": 0.6668,
    }
    chosen, reason = select_model(_fake(means, 0.01), cfg)
    assert chosen == "random_forest"  # LR is 0.007 > 1 SE below; RF is within
    assert f"{se:.4f}" in reason and "pre-registered" in reason
    cfg2 = copy.deepcopy(cfg)
    cfg2["tie_rule"]["within_se"] = 2.0
    assert select_model(_fake(means, 0.01), cfg2)[0] == "logistic_regression"


def test_top_fraction_threshold() -> None:
    p = np.linspace(0, 1, 1000)
    t = top_fraction_threshold(p, 0.2)
    assert np.mean(p >= t) == pytest.approx(0.2, abs=0.002)


def test_patient_bootstrap_reports_group_resampling() -> None:
    r = np.random.default_rng(0)
    y = (r.random(300) < 0.2).astype(int)
    p = r.random(300) + 0.3 * y
    g = r.integers(0, 120, 300)
    ci = bootstrap_ci(y, p, "roc_auc", n=50, groups=g)
    assert ci["resample"] == "group" and ci["low"] <= ci["estimate"] <= ci["high"]


def test_operating_points_and_metadata(trained: Any, models_dir: Path) -> None:
    _, cfg, r = trained
    md = r.metadata
    assert set(md["operating_points"]) == {"primary", "capacity"}
    prim = md["operating_points"]["primary"]
    assert prim["validation"]["sensitivity"] >= 0.80
    assert prim["threshold"] == md["threshold"]["value"]
    cap = md["operating_points"]["capacity"]["validation"]["flagged_share"]
    assert cap == pytest.approx(0.20, abs=0.02)
    assert md["preregistered_rules"]["tie_rule"] == cfg["tie_rule"]
    assert md["bootstrap_ci"]["resample"] == "patient"
    assert "pre-registered rule" in md["selection"]["reason"]
    cb = md["calibration"]["cv_brier_train"]
    diff = abs(cb["sigmoid"]["mean"] - cb["isotonic"]["mean"])
    expected = (
        "sigmoid" if diff < 0.001 else min(("sigmoid", "isotonic"), key=lambda m: cb[m]["mean"])
    )
    assert md["calibration"]["method"] == expected
    assert (models_dir / "readmit_30d" / "metadata.json").exists()
    assert set(r.sensitivity) == {"first_encounter_only", "without_payer_and_specialty"}
    fe = r.sensitivity["first_encounter_only"]
    assert fe["train_rows"] < r.n["train"]
    assert "payer_code" not in r.sensitivity["without_payer_and_specialty"]["features"]


def test_first_encounters_keeps_one_row_per_patient(project: Path) -> None:
    cfg = load_data_config(load_training_config())
    df = load_split("train", cfg, project)
    fe = first_encounters(df, "patient_nbr")
    assert fe["patient_nbr"].is_unique and len(fe) == df["patient_nbr"].nunique()
    assert (
        fe.set_index("patient_nbr")["encounter_id"]
        == df.groupby("patient_nbr")["encounter_id"].min()
    ).all()


def test_training_is_deterministic(tmp_path: Path) -> None:
    from tests.module_c.conftest import make_project

    root = make_project(tmp_path, n_train=500, n_val=250, n_test=30)
    cfg = small_config(["logistic_regression", "lightgbm", "catboost"])
    cfg["sensitivity_analyses"] = {}
    a = train_all(cfg, root)
    b = train_all(cfg, root)
    assert a.selected == b.selected
    np.testing.assert_array_equal(a.val_proba, b.val_proba)
    for n in a.candidates:
        assert a.candidates[n].tuning.best_params == b.candidates[n].tuning.best_params
        np.testing.assert_array_equal(a.candidates[n].val_proba, b.candidates[n].val_proba)
    assert a.metadata["version"] == b.metadata["version"]


def test_report_builds(trained: Any, tmp_path: Path) -> None:
    from modules.hospital_outcome.training.report import build_report, write_report

    _, cfg, r = trained
    text = build_report(r, cfg)
    assert "not a clinical decision tool" in text and "Capacity (top 20% risk)" in text
    assert "1999-2008" in text
    write_report(r, cfg, tmp_path, png=False)
    assert (tmp_path / cfg["output"]["report"]).exists()


def test_ranking_note_compares_validation_with_selection() -> None:
    from modules.hospital_outcome.training.report import ranking_note

    def meta(sel: str) -> dict[str, Any]:
        est = {"random_forest": 0.6705, "catboost": 0.6790}
        return {
            "model_type": sel,
            "bootstrap_ci": {
                "resample": "patient",
                **{
                    f"candidate_{n}_uncalibrated": {
                        "roc_auc": {"estimate": e, "low": e - 0.01, "high": e + 0.01}
                    }
                    for n, e in est.items()
                },
            },
        }

    text = ranking_note(meta("random_forest"))
    assert "catboost had the highest validation ROC-AUC, 0.6790" in text
    assert "0.6705" in text and "selection stands" in text and "Phase 07" in text
    assert "also had the highest" in ranking_note(meta("catboost"))
