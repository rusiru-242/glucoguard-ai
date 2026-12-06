"""The reproducibility verifier's metadata comparison (scripts/verify_reproducibility.py)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "verify_reproducibility", ROOT / "scripts" / "verify_reproducibility.py"
)
assert _spec and _spec.loader
vr = importlib.util.module_from_spec(_spec)
sys.modules["verify_reproducibility"] = vr
_spec.loader.exec_module(vr)


def _ci(v: float) -> dict[str, Any]:
    return {"roc_auc": {"estimate": v, "low": v - 0.05, "high": v + 0.05}}


def _meta(lr: float = 0.70, lgbm: float = 0.68, xgb: float = 0.69) -> dict[str, Any]:
    return {
        "model_type": "logistic_regression",
        "threshold": {"value": 0.2194},
        "bootstrap_ci": {
            "selected_calibrated": _ci(lr),
            "candidate_logistic_regression_uncalibrated": _ci(lr),
            "candidate_lightgbm_uncalibrated": _ci(lgbm),
            "candidate_xgboost_uncalibrated": _ci(xgb),
        },
    }


def test_identical_metadata_passes() -> None:
    d, cand = vr.compare_metadata(_meta(), _meta(), "logistic_regression", None)
    assert d == [] and cand["differences"] == []
    assert sorted(cand["compared"]) == ["lightgbm", "xgboost"]
    assert cand["max_abs_difference"] == 0.0


def test_candidates_not_retrained_are_listed_not_counted() -> None:
    new = _meta()
    del new["bootstrap_ci"]["candidate_lightgbm_uncalibrated"]
    del new["bootstrap_ci"]["candidate_xgboost_uncalibrated"]
    d, cand = vr.compare_metadata(_meta(), new, "logistic_regression", {"logistic_regression"})
    assert d == [] and cand["differences"] == []
    assert sorted(cand["candidates_not_retrained"]) == ["lightgbm", "xgboost"]


def test_selected_model_is_compared_strictly() -> None:
    d, _ = vr.compare_metadata(_meta(), _meta(lr=0.70 + 1e-9), "logistic_regression", None)
    assert any("candidate_logistic_regression_uncalibrated" in x for x in d)
    assert any("selected_calibrated" in x for x in d)


def test_other_candidates_use_the_stated_tolerance() -> None:
    small = vr.CANDIDATE_CI_TOL / 2
    _, cand = vr.compare_metadata(_meta(), _meta(xgb=0.69 + small), "logistic_regression", None)
    assert cand["differences"] == [] and cand["max_abs_difference"] > 0
    _, cand = vr.compare_metadata(_meta(), _meta(xgb=0.70), "logistic_regression", None)
    assert cand["differences"]  # 0.01 is far above the tolerance


def test_other_differences_still_fail() -> None:
    new = _meta()
    new["threshold"]["value"] = 0.3
    d, _ = vr.compare_metadata(_meta(), new, "logistic_regression", None)
    assert d == ["threshold/value: 0.2194 != 0.3"]


def test_workspace_never_links_writable_files(tmp_path, monkeypatch) -> None:
    """A write to MANIFEST.json in the scratch copy must not reach the checkout."""
    root = tmp_path / "repo"
    raw = root / "datasets" / "early_detection" / "raw"
    raw.mkdir(parents=True)
    (raw / "DEMO_J.xpt").write_bytes(b"xpt")
    manifest = root / "datasets" / "early_detection" / "MANIFEST.json"
    manifest.write_text('{"downloaded_at": "before"}\n', encoding="utf-8")
    (root / "configs").mkdir()
    monkeypatch.setattr(vr, "ROOT", root)
    work = tmp_path / "work"
    vr.make_workspace(work)
    (work / "datasets" / "early_detection" / "MANIFEST.json").write_text("{}", encoding="utf-8")
    assert manifest.read_text(encoding="utf-8") == '{"downloaded_at": "before"}\n'
    assert (work / "datasets" / "early_detection" / "raw" / "DEMO_J.xpt").read_bytes() == b"xpt"
