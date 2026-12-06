"""Additivity on every selected real model (skipped where model binaries or data are absent)."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pytest

from shared.explainability.background import JSON_NAME, load_background
from shared.explainability.data import load_split
from shared.explainability.explainer import ModelExplainer
from shared.utilities.config import load_config
from shared.utilities.paths import get_project_root

ROOT = get_project_root()
pytestmark = [pytest.mark.requires_models, pytest.mark.requires_data]
CFG = load_config("xai.yaml")


def _available(d: str) -> bool:
    base = ROOT / d
    if not (base / "model.joblib").exists() or not (base / JSON_NAME).exists():
        return False
    meta = json.loads((base / "metadata.json").read_text(encoding="utf-8"))
    return (ROOT / meta["training_data"]["val"]["file"]).exists()


@pytest.mark.parametrize("entry", CFG["models"], ids=[m["id"] for m in CFG["models"]])
def test_real_model_additivity_on_validation(entry: dict) -> None:
    if not _available(entry["dir"]):
        pytest.skip("model binary, background or validation data not available")
    d = ROOT / entry["dir"]
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    feats = meta["features"]["numeric"] + meta["features"]["categorical"]
    ex = ModelExplainer(joblib.load(d / "model.joblib"), feats, load_background(d, ROOT), n_jobs=1)
    X = load_split(meta, "val", ROOT)[feats].iloc[:25]
    e = ex.explain(X)  # raises AdditivityError on a gap > 1e-4
    assert e.meta["max_additivity_gap"] <= CFG["additivity_tolerance"]
    assert np.isfinite(e.shap_values).all()
    assert ex.background_rows <= CFG["background"]["max_rows"]
