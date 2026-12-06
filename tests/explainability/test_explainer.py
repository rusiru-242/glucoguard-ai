"""Explainer layer on synthetic pipelines: additivity, one-hot aggregation, determinism."""

from __future__ import annotations

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from modules.early_detection.training.calibration import CalibratedModel, Calibrator
from shared.explainability.background import (
    BackgroundError,
    build_background,
    load_background,
    sample_positions,
)
from shared.explainability.data import HeldOutAccessError, load_split, split_path
from shared.explainability.explainer import (
    AdditivityError,
    ModelBundle,
    ModelExplainer,
    explain,
    raw_output,
)
from shared.explainability.feature_map import aggregation_matrix, column_owners
from shared.utilities.download import sha256_file

NUM = ["age", "bmi", "sbp"]
CAT = ["race", "smoking"]
FEATURES = NUM + CAT


def _data(n: int, seed: int) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(
        {
            "age": rng.uniform(20, 80, n),
            "bmi": rng.normal(28, 5, n),
            "sbp": rng.normal(125, 15, n),
            "race": rng.choice(["a", "b", "c"], n),
            "smoking": rng.choice(["never", "former", "current"], n),
        }
    )
    X.loc[rng.random(n) < 0.1, "bmi"] = np.nan
    X.loc[rng.random(n) < 0.05, "smoking"] = np.nan
    logit = 0.04 * (X["age"] - 50) + 0.08 * (X["bmi"].fillna(28) - 28) + (X["race"] == "b") - 0.5
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int).to_numpy()
    return X, y


def _prep(scale: bool) -> ColumnTransformer:
    num_steps: list = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    cat = Pipeline(
        [
            ("impute", SimpleImputer(strategy="constant", fill_value="Missing")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer([("num", Pipeline(num_steps), NUM), ("cat", cat, CAT)])


CLASSIFIERS = {
    "lr": (lambda: LogisticRegression(max_iter=2000), True, "log_odds"),
    "rf": (
        lambda: RandomForestClassifier(n_estimators=30, max_depth=4, random_state=0),
        False,
        "probability",
    ),
    "lightgbm": (
        lambda: lgb.LGBMClassifier(n_estimators=30, num_leaves=8, verbose=-1, random_state=0),
        False,
        "log_odds",
    ),
    "xgboost": (
        lambda: xgb.XGBClassifier(n_estimators=30, max_depth=3, random_state=0),
        False,
        "log_odds",
    ),
}


@pytest.fixture(scope="module")
def data() -> dict[str, tuple[pd.DataFrame, np.ndarray]]:
    return {"train": _data(600, 1), "val": _data(200, 2)}


def _fit(name: str, X: pd.DataFrame, y: np.ndarray, method: str = "sigmoid") -> CalibratedModel:
    make, scale, _ = CLASSIFIERS[name]
    base = Pipeline([("prep", _prep(scale)), ("clf", make())]).fit(X, y)
    cal = Calibrator(method).fit(base.predict_proba(X)[:, 1], y)
    return CalibratedModel(base, cal)


@pytest.mark.parametrize("name", list(CLASSIFIERS))
def test_additivity_for_every_explainer(name: str, data: dict) -> None:
    (Xtr, ytr), (Xva, _) = data["train"], data["val"]
    model = _fit(name, Xtr, ytr)
    ex = ModelExplainer(model, FEATURES, Xtr.iloc[:100], n_jobs=1)
    e = ex.explain(Xva)
    assert e.output_space == CLASSIFIERS[name][2]
    assert e.shap_values.shape == (len(Xva), len(FEATURES))
    recon = e.base_value + e.shap_values.sum(axis=1)
    np.testing.assert_allclose(recon, e.output, atol=1e-4)
    np.testing.assert_allclose(e.output, raw_output(ex.clf, ex.transform(Xva)))
    np.testing.assert_allclose(e.probability, model.predict_proba(Xva)[:, 1])


def test_additivity_violation_raises(data: dict) -> None:
    (Xtr, ytr), (Xva, _) = data["train"], data["val"]
    ex = ModelExplainer(_fit("lr", Xtr, ytr), FEATURES, Xtr.iloc[:100])
    ex.base_value += 0.01  # break the identity
    with pytest.raises(AdditivityError):
        ex.explain(Xva)


def test_one_hot_and_indicator_columns_aggregate_to_original_feature(data: dict) -> None:
    (Xtr, ytr), (Xva, _) = data["train"], data["val"]
    ex = ModelExplainer(_fit("lr", Xtr, ytr), FEATURES, Xtr.iloc[:100])
    owners = column_owners(ex.pre)
    names = list(ex.pre.get_feature_names_out())
    assert len(owners) == len(names)
    # race one-hot columns and the bmi missing indicator belong to their source feature
    assert [o for o, n in zip(owners, names, strict=True) if n.startswith("cat__race_")] == [
        "race"
    ] * 3
    assert owners[names.index("num__missingindicator_bmi")] == "bmi"
    cols = ex.column_values(ex.transform(Xva))
    agg = cols @ aggregation_matrix(owners, FEATURES)
    for j, f in enumerate(FEATURES):
        mask = np.array([o == f for o in owners])
        np.testing.assert_allclose(agg[:, j], cols[:, mask].sum(axis=1))
    np.testing.assert_allclose(agg.sum(axis=1), cols.sum(axis=1))


def test_aggregation_matrix_rejects_unknown_owner() -> None:
    with pytest.raises(ValueError, match="unknown features"):
        aggregation_matrix(["age", "ghost"], ["age"])


@pytest.mark.parametrize("name", ["lr", "rf"])
def test_same_input_same_explanation(name: str, data: dict) -> None:
    (Xtr, ytr), (Xva, _) = data["train"], data["val"]
    model = _fit(name, Xtr, ytr)
    a = ModelExplainer(model, FEATURES, Xtr.iloc[:100], n_jobs=1).explain(Xva)
    b = ModelExplainer(model, FEATURES, Xtr.iloc[:100], n_jobs=1).explain(Xva)
    np.testing.assert_array_equal(a.shap_values, b.shap_values)
    assert a.base_value == b.base_value


def test_parallel_tree_explanation_equals_serial(data: dict) -> None:
    (Xtr, ytr), _ = data["train"], data["val"]
    model = _fit("rf", Xtr, ytr)
    serial = ModelExplainer(model, FEATURES, Xtr.iloc[:50], n_jobs=1).explain(Xtr)
    par = ModelExplainer(model, FEATURES, Xtr.iloc[:50], n_jobs=2).explain(Xtr)
    np.testing.assert_allclose(serial.shap_values, par.shap_values, atol=1e-12)


def test_explain_interface_uses_bundle(data: dict) -> None:
    (Xtr, ytr), (Xva, _) = data["train"], data["val"]
    model = _fit("lr", Xtr, ytr, "isotonic")
    meta = {"features": {"numeric": NUM, "categorical": CAT}}
    bundle = ModelBundle(model, meta, Xtr.iloc[:100])
    e = explain(bundle, Xva.iloc[:5])
    assert e.explainer == "LinearExplainer" and len(e) == 5
    assert bundle.explainer is not None  # cached


# ------------------------------------------------------------------ background + data access
def _project(tmp_path: Path, data: dict) -> tuple[Path, Path]:
    (Xtr, ytr), (Xva, yva) = data["train"], data["val"]
    proc = tmp_path / "datasets" / "x" / "processed"
    proc.mkdir(parents=True)
    files = {}
    for name, (X, y) in {"train": (Xtr, ytr), "val": (Xva, yva), "test": (Xva, yva)}.items():
        X.assign(label=y).to_parquet(proc / f"{name}.parquet")
        files[name] = {
            "file": f"datasets/x/processed/{name}.parquet",
            "sha256": sha256_file(proc / f"{name}.parquet"),
        }
    (tmp_path / "datasets" / "x" / "SPLITS.json").write_text(json.dumps({"splits": files}))
    model_dir = tmp_path / "models" / "m"
    model_dir.mkdir(parents=True)
    import joblib

    joblib.dump(_fit("lr", Xtr, ytr), model_dir / "model.joblib")
    meta = {
        "label": "label",
        "version": "v1",
        "model_sha256": sha256_file(model_dir / "model.joblib"),
        "features": {"numeric": NUM, "categorical": CAT},
        "training_data": {
            "splits_manifest": "datasets/x/SPLITS.json",
            "train": files["train"],
            "val": files["val"],
        },
    }
    (model_dir / "metadata.json").write_text(json.dumps(meta))
    return tmp_path, model_dir


def test_background_is_seeded_saved_and_hash_checked(tmp_path: Path, data: dict) -> None:
    root, model_dir = _project(tmp_path, data)
    bg = build_background(model_dir, root, max_rows=100, seed=7)
    rec = json.loads((model_dir / "xai_background.json").read_text())
    assert len(bg) == 100 and rec["rows"] == 100 and rec["seed"] == 7
    assert rec["row_positions"] == list(sample_positions(600, 100, 7))
    pd.testing.assert_frame_equal(load_background(model_dir, root), bg)
    # rebuilt from TRAIN by position when the cache is gone
    (model_dir / "xai_background.parquet").unlink()
    pd.testing.assert_frame_equal(load_background(model_dir, root), bg)
    # a changed metadata.json invalidates the background
    meta = json.loads((model_dir / "metadata.json").read_text())
    (model_dir / "metadata.json").write_text(json.dumps({**meta, "version": "v2"}))
    with pytest.raises(BackgroundError):
        load_background(model_dir, root)


def test_small_train_uses_every_row() -> None:
    assert list(sample_positions(30, 500, 1)) == list(range(30))


def test_test_split_is_never_read(tmp_path: Path, data: dict) -> None:
    root, model_dir = _project(tmp_path, data)
    meta = json.loads((model_dir / "metadata.json").read_text())
    with pytest.raises(HeldOutAccessError):
        load_split(meta, "test", root)
    sneaky = {
        **meta,
        "training_data": {
            **meta["training_data"],
            "val": {"file": "datasets/x/processed/test.parquet"},
        },
    }
    with pytest.raises(HeldOutAccessError):
        split_path(sneaky, "val", root)
    assert len(load_split(meta, "val", root)) == 200


def test_explain_workers_setting() -> None:
    from shared.explainability.explainer import default_n_jobs

    assert default_n_jobs("1", cpus=16) == 1
    assert default_n_jobs("3", cpus=2) == 3
    assert default_n_jobs("", cpus=16) == 8  # empty = unset
    assert default_n_jobs("", cpus=4) == 3
    assert default_n_jobs("", cpus=1) == 1
    with pytest.raises(ValueError, match="EXPLAIN_WORKERS"):
        default_n_jobs("0", cpus=4)
