"""Golden regression: 50 fixed VALIDATION rows per module through the real API.

The API's outputs (status, probability, risk category, flags, top-3 factors) must equal the
committed golden JSON exactly. A second check ties the golden numbers to the models themselves:
each probability equals the stored model scoring the stored feature row (to the API's 4-decimal
rounding), so the golden files cannot be pinning an input-mapping error.
"""

from __future__ import annotations

import json
from typing import Any

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tests.integration.inputs import ENDPOINTS, GOLDEN_DIR, ROOT, inputs, project, sha256

pytestmark = [pytest.mark.requires_models, pytest.mark.requires_data]
API = "/api/v1"


def _golden(code: str) -> dict[str, Any]:
    return json.loads((GOLDEN_DIR / f"module_{code.lower()}.json").read_text(encoding="utf-8"))


def _check_split(code: str) -> tuple[list[int], list[dict[str, Any]]]:
    gold = _golden(code)
    pos, recs, path = inputs(code)
    assert path.relative_to(ROOT).as_posix() == gold["split"]
    assert sha256(path) == gold["split_sha256"], f"{gold['split']} differs from the golden run"
    assert pos == [r["position"] for r in gold["rows"]]
    return pos, recs


@pytest.mark.parametrize("code", list(ENDPOINTS))
def test_api_matches_golden(real_client: TestClient, code: str) -> None:
    gold = _golden(code)
    _, recs = _check_split(code)
    versions = {m["id"]: m["version"] for m in real_client.get(f"{API}/models").json()["models"]}
    for model_id, version in gold["model_versions"].items():
        assert versions[model_id] == version, model_id
    mismatches = []
    for rec, row in zip(recs, gold["rows"], strict=True):
        r = real_client.post(gold["endpoint"], json=rec)
        assert r.status_code == 200, r.text[:300]
        got = project(r.json())
        if got != row["output"]:
            mismatches.append(row["position"])
    assert not mismatches, f"{len(mismatches)} rows differ from golden: {mismatches[:10]}"


@pytest.mark.parametrize("code", list(ENDPOINTS))
def test_explanations_only_for_ok(code: str) -> None:
    for row in _golden(code)["rows"]:
        out = row["output"]
        # Module B explains each complication, not the overall result
        parts = list(out["complications"].values()) if "complications" in out else [out]
        for part in parts:
            has = "explanation" in part
            assert has == (part["status"] == "ok"), (row["position"], part["status"])


def _model_probs(model_dir: str, rows: pd.DataFrame) -> np.ndarray:
    d = ROOT / "models" / model_dir
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    feats = meta["features"]["numeric"] + meta["features"]["categorical"]
    model = joblib.load(d / "model.joblib")
    return np.asarray(model.predict_proba(rows[feats])[:, 1])


CROSS: dict[str, list[tuple[str, tuple[str, ...]]]] = {  # module -> [(model dir, output path)]
    "A": [("module_a/elevated_risk", ("probability",))],
    "B": [
        ("module_b/kidney_reduced", ("complications", "kidney", "probability")),
        ("module_b/cardiovascular", ("complications", "cardiovascular", "probability")),
        ("module_b/eye", ("complications", "eye", "probability")),
    ],
    "C": [("module_c/readmit_30d", ("probability",))],
}


@pytest.mark.parametrize("code", list(CROSS))
def test_golden_equals_model_on_stored_features(code: str) -> None:
    from tests.integration.inputs import split_path

    gold = _golden(code)
    df = pd.read_parquet(split_path(code))
    pos = [r["position"] for r in gold["rows"]]
    rows = df.iloc[pos]
    for model_dir, keys in CROSS[code]:
        expected = _model_probs(model_dir, rows)
        checked = 0
        for row, p in zip(gold["rows"], expected, strict=True):
            node: Any = row["output"]
            for k in keys[:-1]:
                node = node.get(k, {})
            if node.get("status") != "ok":
                continue
            assert node[keys[-1]] == pytest.approx(float(p), abs=5.1e-5), (model_dir, row)
            checked += 1
        assert checked >= 40, (model_dir, checked)
