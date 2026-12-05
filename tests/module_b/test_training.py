"""Module B training: forbidden features, feature budget, pre-registered rules, determinism."""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from modules.complication_intelligence.cardiovascular.survival.train import (
    TooManyPredictorsError,
    train_survival_model,
)
from modules.complication_intelligence.training.calibration import choose_method
from modules.complication_intelligence.training.data import (
    FeatureBudgetError,
    check_feature_budget,
    classifier_data_config,
    feature_spec,
    load_manifest,
    load_module_config,
    load_split,
)
from modules.complication_intelligence.training.train import (
    preregistered_rules,
    train_classifier,
    train_classifiers,
)
from modules.complication_intelligence.training.tuning import select_model
from shared.data_processing.features import LeakageError
from tests.module_b.conftest import small_config

CLASSIFIERS = ["kidney", "kidney_reduced", "cardiovascular", "eye", "neuropathy"]

# The rules committed in `docs(module-b): pre-register model selection rules`.
PREREGISTERED = {
    "primary_metric": "roc_auc",
    "candidates": ["logistic_regression", "lightgbm", "xgboost"],
    "tie_rule": {
        "within_sd": 1.0,
        "simplicity_order": ["logistic_regression", "lightgbm", "xgboost"],
    },
    "threshold": {"rule": "min_sensitivity", "target": 0.80, "chosen_on": "validation"},
    "prefer_sigmoid_below": 0.001,
    "events_per_variable": 10,
}

# One label-defining variable per complication that must be refused.
LEAKS = {
    "kidney": ["URDACT", "LBXSCR", "egfr_ckd_epi_2021", "KIQ022"],
    "cardiovascular": ["MCQ160B", "MCQ160F", "cvd_any"],
    "eye": ["DIQ080", "VIQ200", "retinopathy"],
    "neuropathy": ["LEALPN", "LEXRPN", "peripheral_neuropathy"],
}
LEAKS["kidney_reduced"] = LEAKS["kidney"]


def test_config_holds_the_preregistered_rules() -> None:
    m = load_module_config()["modelling"]
    assert m["primary_metric"] == PREREGISTERED["primary_metric"]
    assert m["candidates"] == PREREGISTERED["candidates"]
    assert m["tie_rule"] == PREREGISTERED["tie_rule"]
    assert m["threshold"] == PREREGISTERED["threshold"]
    assert m["calibration"]["prefer_sigmoid_below"] == PREREGISTERED["prefer_sigmoid_below"]
    assert m["feature_budget"]["events_per_variable"] == PREREGISTERED["events_per_variable"]
    assert "random_forest" not in m["models"]


@pytest.mark.parametrize("name", CLASSIFIERS)
def test_forbidden_features_are_refused(name: str) -> None:
    cfg = load_module_config()
    feature_spec(classifier_data_config(cfg, name))  # the real list passes
    for col in LEAKS[name]:
        bad = copy.deepcopy(cfg)
        bad["modelling"]["classifiers"][name]["features"]["numeric"].append(col)
        with pytest.raises(LeakageError):
            feature_spec(classifier_data_config(bad, name))


def test_survival_forbidden_predictor_is_refused(project: Path) -> None:
    cfg = small_config()
    man = load_manifest(cfg, project)
    tr = load_split("cardiovascular_survival", "train", cfg, project, man)
    va = load_split("cardiovascular_survival", "val", cfg, project, man)
    bad = copy.deepcopy(cfg)
    bad["modelling"]["survival"]["predictors"] = ["RIDAGEYR", "followup_months"]
    with pytest.raises(LeakageError):
        train_survival_model(bad, tr, va, man)
    bad["modelling"]["survival"]["predictors"] = [f"x{i}" for i in range(11)]
    with pytest.raises(TooManyPredictorsError):
        train_survival_model(bad, tr, va, man)


def test_forbidden_features_never_reach_a_trained_model(trained: Any) -> None:
    _, cfg, results, survival = trained
    for r in results:
        spec = feature_spec(classifier_data_config(cfg, r.name))
        used = list(r.model.base.named_steps["prep"].feature_names_in_)
        assert used == spec.all
        assert not spec.forbidden_in(used)
        assert used == r.metadata["features"]["numeric"] + r.metadata["features"]["categorical"]
    assert survival.metadata["predictors"] == cfg["modelling"]["survival"]["predictors"]


@pytest.mark.parametrize("name", CLASSIFIERS)
def test_feature_budget_respected_by_config(name: str) -> None:
    cfg = load_module_config()
    clf = cfg["modelling"]["classifiers"][name]
    spec = feature_spec(classifier_data_config(cfg, name))
    budget = check_feature_budget(spec, int(clf["train_positives"]), cfg)
    assert len(spec.all) <= budget == clf["train_positives"] // 10


def test_feature_budget_violation_raises() -> None:
    cfg = load_module_config()
    spec = feature_spec(classifier_data_config(cfg, "neuropathy"))
    with pytest.raises(FeatureBudgetError):
        check_feature_budget(spec, 10 * len(spec.all) - 1, cfg)


def test_training_checks_budget_against_actual_positives(project: Path) -> None:
    cfg = small_config()
    man = load_manifest(cfg, project)
    tr = load_split("neuropathy", "train", cfg, project, man)
    va = load_split("neuropathy", "val", cfg, project, man)
    label = cfg["modelling"]["classifiers"]["neuropathy"]["label"]
    tr = tr[tr[label] == 0].iloc[:300].copy()
    pos = load_split("neuropathy", "train", cfg, project, man)
    tr = pd.concat([tr, pos[pos[label] == 1].iloc[:50]])  # 50 positives -> budget 5 < 11
    with pytest.raises(FeatureBudgetError):
        train_classifier("neuropathy", cfg, tr, va, man)


def _fake(means: dict[str, float], sd: float) -> dict[str, Any]:
    return {n: SimpleNamespace(cv={"roc_auc": {"mean": m, "std": sd}}) for n, m in means.items()}


def test_selection_uses_the_preregistered_tie_rule() -> None:
    m = load_module_config()["modelling"]
    # xgboost best, LR within 1 SD of xgboost's -> LR (simplest tied)
    chosen, _ = select_model(
        _fake({"logistic_regression": 0.80, "lightgbm": 0.79, "xgboost": 0.81}, 0.02), m
    )
    assert chosen == "logistic_regression"
    # LR more than 1 SD below, LightGBM within -> LightGBM
    chosen, _ = select_model(
        _fake({"logistic_regression": 0.77, "lightgbm": 0.805, "xgboost": 0.81}, 0.02), m
    )
    assert chosen == "lightgbm"
    # nothing tied -> best
    chosen, reason = select_model(
        _fake({"logistic_regression": 0.70, "lightgbm": 0.75, "xgboost": 0.81}, 0.02), m
    )
    assert chosen == "xgboost" and "pre-registered" in reason
    # changing the configured rule changes the outcome: the code reads the config
    m2 = copy.deepcopy(m)
    m2["tie_rule"]["within_sd"] = 0.1
    chosen, _ = select_model(
        _fake({"logistic_regression": 0.80, "lightgbm": 0.79, "xgboost": 0.81}, 0.02), m2
    )
    assert chosen == "xgboost"


def test_calibration_uses_the_preregistered_rule() -> None:
    cal = load_module_config()["modelling"]["calibration"]
    near = {"sigmoid": {"mean": 0.1705}, "isotonic": {"mean": 0.1700}}
    far = {"sigmoid": {"mean": 0.1720}, "isotonic": {"mean": 0.1700}}
    worse_iso = {"sigmoid": {"mean": 0.1700}, "isotonic": {"mean": 0.1720}}
    assert choose_method(near, cal) == "sigmoid"  # isotonic lower, but within 0.001
    assert choose_method(far, cal) == "isotonic"
    assert choose_method(worse_iso, cal) == "sigmoid"


def test_threshold_meets_target_sensitivity(trained: Any) -> None:
    _, cfg, results, _ = trained
    target = cfg["modelling"]["threshold"]["target"]
    for r in results:
        assert r.final["at_threshold"]["recall"] >= target
        assert r.metadata["threshold"]["chosen_on"] == "validation"


def test_metadata_records_rules_budget_cis_and_flags(trained: Any, models_dir: Path) -> None:
    _, cfg, results, survival = trained
    for r in results:
        md = r.metadata
        assert md["preregistered_rules"] == preregistered_rules(cfg["modelling"])
        assert md["exploratory"] is False
        assert md["feature_budget"]["n_features"] <= md["feature_budget"]["budget"]
        ci = md["bootstrap_ci"]["selected_calibrated"]["roc_auc"]
        assert ci["low"] <= ci["estimate"] <= ci["high"]
        assert (models_dir / r.name / "metadata.json").exists()
        assert "pre-registered rule" in md["selection"]["reason"]
    assert survival.metadata["exploratory"] is True
    assert survival.metadata["events"]["train"] > 0
    kidney = next(r for r in results if r.name == "kidney")
    assert "without_bun_uric_acid" in kidney.sensitivity
    assert "LBXSBU" not in kidney.sensitivity["without_bun_uric_acid"]["features"]


def test_subgroup_flags_need_enough_positives(trained: Any) -> None:
    _, cfg, results, _ = trained
    min_pos = cfg["modelling"]["subgroups"]["min_positives_to_flag"]
    for r in results:
        for g in r.subgroups:
            if g["flagged"]:
                assert g["positives"] >= min_pos and g["below_gap"]


def test_training_is_deterministic(project: Path) -> None:
    cfg = small_config()
    a = train_classifiers(cfg, project, ["neuropathy"])[0]
    b = train_classifiers(cfg, project, ["neuropathy"])[0]
    assert a.selected == b.selected
    np.testing.assert_array_equal(a.val_proba, b.val_proba)
    for name in a.candidates:
        assert a.candidates[name].tuning.best_params == b.candidates[name].tuning.best_params
        np.testing.assert_array_equal(a.candidates[name].val_proba, b.candidates[name].val_proba)
    assert a.metadata["version"] == b.metadata["version"]


def test_report_builds_from_results(trained: Any, tmp_path: Path) -> None:
    from modules.complication_intelligence.training.report import build_report, write_report

    root, cfg, results, survival = trained
    text = build_report(results, survival, cfg)
    assert "not a clinical diagnosis tool" in text
    assert "Exploratory" in text and "C-index" in text
    for r in results:
        assert f"## {r.name}" in text
    write_report(results, survival, cfg, tmp_path, png=False)
    out = cfg["modelling"]["output"]
    assert (tmp_path / out["report"]).exists() and (tmp_path / out["metrics_json"]).exists()


def test_kidney_reduced_model_is_saved_without_bun_and_uric_acid(
    trained: Any, models_dir: Path
) -> None:
    _, cfg, results, _ = trained
    r = next(r for r in results if r.name == "kidney_reduced")
    full = next(r for r in results if r.name == "kidney")
    used = r.metadata["features"]["numeric"] + r.metadata["features"]["categorical"]
    assert not {"LBXSBU", "LBXSUA"} & set(used)
    assert set(used) == set(
        full.metadata["features"]["numeric"] + full.metadata["features"]["categorical"]
    ) - {"LBXSBU", "LBXSUA"}
    assert r.metadata["dataset"] == "kidney" and r.label == full.label
    assert r.metadata["training_data"]["train"]["sha256"] == (
        full.metadata["training_data"]["train"]["sha256"]
    )
    assert r.metadata["version"] != full.metadata["version"]
    assert (models_dir / "kidney_reduced" / "metadata.json").exists()
    assert (models_dir / "kidney_reduced" / "model.joblib").exists()
    assert r.stem == "kidney_reduced" and full.stem == "kidney_disease"
