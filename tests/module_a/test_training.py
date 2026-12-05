"""Module A training: leakage-safe pipelines, tuning, calibration, thresholds, metadata."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from sklearn.model_selection import StratifiedKFold, cross_validate

from modules.early_detection.training.calibration import Calibrator, cv_brier
from modules.early_detection.training.data import (
    feature_spec,
    label_data,
    load_data_config,
    load_split,
    load_training_config,
)
from modules.early_detection.training.models import (
    build_pipeline,
    model_names,
    param_distributions,
    pos_weight,
)
from modules.early_detection.training.report import build_report
from modules.early_detection.training.thresholds import categorise, choose_threshold
from modules.early_detection.training.train import LabelResult, train_all
from modules.early_detection.training.tuning import select_model, tune
from shared.evaluation.metrics import (
    calibration_table,
    ranking_metrics,
    threshold_for_sensitivity,
    threshold_metrics,
)
from shared.utilities.download import sha256_file
from tests.module_a.conftest import make_project, small_training_config

Trained = tuple[Path, dict[str, Any], list[LabelResult]]


def _train_data(project: Path, label: str = "elevated_risk") -> Any:
    data_cfg = load_data_config(load_training_config())
    df = load_split("train", data_cfg, project)
    return data_cfg, label_data(df, feature_spec(data_cfg), label, "WTMEC2YR")


# ------------------------------------------------------------------ models / pipelines
def test_every_configured_model_builds_a_pipeline(project: Path) -> None:
    cfg = load_training_config()
    data_cfg, tr = _train_data(project)
    assert model_names(cfg) == ["logistic_regression", "random_forest", "xgboost", "lightgbm"]
    for name in model_names(cfg):
        pipe = build_pipeline(name, data_cfg, cfg, tr.y)
        assert [s for s, _ in pipe.steps] == ["prep", "clf"]
        assert param_distributions(name, cfg)
    lr = build_pipeline("logistic_regression", data_cfg, cfg, tr.y)
    assert lr.named_steps["clf"].class_weight == "balanced"
    assert lr.named_steps["clf"].l1_ratio == 0  # L2
    num = lr.named_steps["prep"].transformers[0][1]
    assert "scale" in num.named_steps
    xgb = build_pipeline("xgboost", data_cfg, cfg, tr.y)
    assert xgb.named_steps["clf"].get_params()["scale_pos_weight"] == pytest.approx(
        pos_weight(tr.y)
    )


def test_preprocessing_is_fitted_only_on_training_folds(project: Path) -> None:
    """Inside CV, each fold's imputer medians equal that fold's TRAINING rows' medians."""
    cfg = load_training_config()
    data_cfg, tr = _train_data(project)
    pipe = build_pipeline("logistic_regression", data_cfg, cfg, tr.y)
    cv = StratifiedKFold(3, shuffle=True, random_state=0)
    out = cross_validate(pipe, tr.X, tr.y, cv=cv, return_estimator=True, return_indices=True)
    col = "LBXTC"
    assert tr.X[col].isna().any()
    numeric = feature_spec(data_cfg).numeric
    j = numeric.index(col)
    medians = []
    for est, train_idx in zip(out["estimator"], out["indices"]["train"], strict=True):
        imputer = est.named_steps["prep"].named_transformers_["num"].named_steps["impute"]
        fold_median = float(tr.X[col].iloc[train_idx].median())
        assert imputer.statistics_[j] == pytest.approx(fold_median)
        medians.append(imputer.statistics_[j])
    assert len(set(np.round(medians, 6))) > 1  # really refitted per fold


def test_tune_returns_refitted_pipeline_and_cv_summary(project: Path) -> None:
    cfg = small_training_config(models=["logistic_regression"])
    data_cfg, tr = _train_data(project)
    res = tune("logistic_regression", data_cfg, cfg, tr.X, tr.y, "roc_auc")
    assert [s for s, _ in res.estimator.steps] == ["prep", "clf"]
    assert len(res.cv_folds["roc_auc"]) == cfg["cv"]["n_splits"]
    assert res.cv["roc_auc"]["mean"] == pytest.approx(np.mean(res.cv_folds["roc_auc"]))
    assert res.cv["brier"]["mean"] > 0  # sign restored
    assert "C" in res.best_params
    assert res.search_seconds > 0


def test_select_model_prefers_simpler_within_tolerance() -> None:
    cfg = load_training_config()

    def r(v: float) -> Any:
        return SimpleNamespace(cv={"roc_auc": {"mean": v, "std": 0.01}})

    chosen, reason = select_model(
        {"xgboost": r(0.800), "logistic_regression": r(0.797), "random_forest": r(0.790)},
        "roc_auc",
        cfg,
    )
    assert chosen == "logistic_regression" and "simpler" in reason
    chosen, _ = select_model({"xgboost": r(0.820), "logistic_regression": r(0.797)}, "roc_auc", cfg)
    assert chosen == "xgboost"


# ------------------------------------------------------------------ metrics / thresholds
def test_threshold_for_sensitivity_is_highest_meeting_target() -> None:
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1, 1, 0])
    p = np.array([0.1, 0.2, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    t = threshold_for_sensitivity(y, p, 0.8)
    assert t == pytest.approx(0.5)  # 4/5 positives have p >= 0.5; 0.6 gives only 3/5
    assert threshold_metrics(y, p, t)["recall"] >= 0.8
    assert threshold_metrics(y, p, 0.6)["recall"] < 0.8
    assert choose_threshold(y, p, {"rule": "min_sensitivity", "target": 0.8}) == t
    with pytest.raises(ValueError):
        choose_threshold(y, p, {"rule": "youden"})


def test_threshold_metrics_confusion_matrix_and_weights() -> None:
    y = np.array([1, 1, 0, 0])
    p = np.array([0.9, 0.2, 0.8, 0.1])
    m = threshold_metrics(y, p, 0.5)
    assert m["confusion_matrix"] == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}
    assert m["specificity"] == 0.5 and m["npv"] == 0.5
    w = threshold_metrics(y, p, 0.5, np.array([3.0, 1.0, 1.0, 1.0]))
    assert w["recall"] == pytest.approx(0.75)
    assert w["confusion_matrix"] == m["confusion_matrix"]  # counts stay unweighted


def test_categorise_uses_given_threshold() -> None:
    cats = {"negative": "Lower risk", "positive": "Elevated risk"}
    out = categorise(np.array([0.1, 0.3, 0.29999]), 0.3, cats)
    assert list(out) == ["Lower risk", "Elevated risk", "Lower risk"]


def test_ranking_metrics_handle_single_class() -> None:
    m = ranking_metrics(np.array([0, 0]), np.array([0.1, 0.2]))
    assert np.isnan(m["roc_auc"]) and m["prevalence"] == 0


# ------------------------------------------------------------------ calibration
@pytest.mark.parametrize("method", ["sigmoid", "isotonic", "none"])
def test_calibrators_are_monotone_and_bounded(method: str) -> None:
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 2000)
    y = (rng.uniform(0, 1, 2000) < p**2).astype(int)  # over-confident raw scores
    cal = Calibrator(method).fit(p, y)
    grid = np.linspace(0, 1, 101)
    out = cal.transform(grid)
    assert np.all((out >= 0) & (out <= 1))
    assert np.all(np.diff(out) >= -1e-9)


def test_cv_brier_prefers_calibration_for_miscalibrated_scores() -> None:
    rng = np.random.default_rng(1)
    p = rng.uniform(0, 1, 3000)
    y = (rng.uniform(0, 1, 3000) < p**3).astype(int)
    scores = cv_brier(p, y, None, ["sigmoid", "isotonic"], 5, 0)
    assert min(scores["sigmoid"]["mean"], scores["isotonic"]["mean"]) < scores["none"]["mean"]
    table = calibration_table(y, p, 10)
    assert sum(r["n"] for r in table) == len(y)


# ------------------------------------------------------------------ end-to-end artifacts
def test_metadata_written_with_required_fields(trained: Trained) -> None:
    root, cfg, results = trained
    manifest = json.loads(
        (root / "datasets/early_detection/SPLITS.json").read_text(encoding="utf-8")
    )
    for res in results:
        d = root / cfg["output"]["models_dir"] / res.label
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        for key in (
            "model_type",
            "hyperparameters",
            "features",
            "forbidden",
            "threshold",
            "calibration",
            "training_data",
            "libraries",
            "seed",
            "validation_metrics",
            "created_at",
            "version",
            "model_sha256",
        ):
            assert key in meta, key
        assert meta["model_sha256"] == sha256_file(d / "model.joblib")
        assert meta["threshold"]["value"] == pytest.approx(res.final["threshold"])
        assert meta["threshold"]["chosen_on"] == "validation"
        assert meta["calibration"]["method"] in {"sigmoid", "isotonic"}
        assert meta["training_data"]["train"]["sha256"] == manifest["splits"]["train"]["sha256"]
        assert meta["training_data"]["val"]["sha256"] == manifest["splits"]["val"]["sha256"]
        assert "not used" in meta["training_data"]["test"]
        assert "LBXGH" in meta["forbidden"]["columns"]
        assert not set(meta["features"]["numeric"]) & set(meta["forbidden"]["columns"])
        assert meta["seed"] == cfg["seed"]
        assert "scikit-learn" in meta["libraries"]


def test_final_threshold_meets_target_sensitivity_on_validation(trained: Trained) -> None:
    _, cfg, results = trained
    for res in results:
        target = cfg["labels"][res.label]["threshold"]["target"]
        assert res.final["at_threshold"]["recall"] >= target
        assert set(res.candidates) == set(cfg["models"])
        assert res.weighting["kept"] in {"weighted", "unweighted"}
        assert res.subgroups and {"RIAGENDR", "age_group", "RIDRETH3", "bp_method"} == {
            r["variable"] for r in res.subgroups
        }


def test_report_contains_every_model_and_label(trained: Trained) -> None:
    _, cfg, results = trained
    text = build_report(results, cfg)
    for res in results:
        assert f"`{res.label}`" in text
        for name in res.candidates:
            assert name in text
    assert "not a clinical diagnosis tool" in text
    assert "2021-2023" in text and "Phase 07" in text


def test_training_is_deterministic_with_seed(tmp_path: Path) -> None:
    runs = []
    for k in range(2):
        root = make_project(tmp_path / f"run{k}")
        cfg = small_training_config(models=["logistic_regression", "lightgbm"])
        (res,) = train_all(cfg, root, labels=["undiagnosed_diabetes"])
        runs.append(res)
    a, b = runs
    assert a.selected == b.selected
    assert a.final["threshold"] == b.final["threshold"]
    np.testing.assert_array_equal(a.val_proba, b.val_proba)
    for name in a.candidates:
        assert a.candidates[name].tuning.best_params == b.candidates[name].tuning.best_params
    assert a.metadata["version"] == b.metadata["version"]


def test_secondary_model_metadata_has_lab_test_flag_yield(trained: Trained) -> None:
    root, cfg, results = trained
    by = {r.label: r for r in results}
    assert by["elevated_risk"].metadata["flag"] is None
    meta = json.loads(
        (root / cfg["output"]["models_dir"] / "undiagnosed_diabetes" / "metadata.json").read_text(
            encoding="utf-8"
        )
    )
    flag = meta["flag"]
    assert flag["name"] == "recommend_lab_test"
    assert flag["display"] == "Consider an HbA1c or fasting glucose test"
    res = by["undiagnosed_diabetes"]
    at = res.final["at_threshold"]
    assert flag["validation"]["ppv"] == pytest.approx(at["precision"])
    assert flag["validation"]["npv"] == pytest.approx(at["npv"])
    flagged = float(np.mean(res.val_proba >= res.final["threshold"]))
    assert flag["validation"]["flag_rate"] == pytest.approx(flagged)
    assert "recommend_lab_test" in build_report(results, cfg)


def test_threshold_metrics_positive_rate() -> None:
    m = threshold_metrics(np.array([1, 0, 0, 0]), np.array([0.9, 0.8, 0.1, 0.2]), 0.5)
    assert m["positive_rate"] == 0.5


def test_report_has_limitations_and_fairness_section(trained: Trained) -> None:
    _, cfg, results = trained
    text = build_report(results, cfg)
    section = text[text.index("## Limitations and fairness") : text.index("## Data")]
    assert "mexican_american" in section
    for phrase in (
        "Calibration",
        "Ages 80 and over",
        "Blood-pressure method",
        "Optimistic validation thresholds",
        "Missing core fields",
    ):
        assert phrase in section, phrase
    notes = results[0].data_notes
    assert f"{notes['insufficient_data']['share']:.1%}" in section
    assert set(notes["bp_method"]) <= {"auscultatory", "oscillometric", "Missing"}
