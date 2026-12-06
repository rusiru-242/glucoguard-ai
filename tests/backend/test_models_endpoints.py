"""Model catalogue, evaluation dashboard and global explanations."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from shared.utilities.paths import get_project_root
from tests.backend.helpers import API

ROOT = get_project_root()


def test_models_list(client: TestClient) -> None:
    body = client.get(f"{API}/models").json()
    assert "Research prototype" in body["disclaimer"]
    by = {m["id"]: m for m in body["models"]}
    assert set(by) == {
        "module_a.elevated_risk",
        "module_a.undiagnosed_diabetes",
        "module_b.kidney_reduced",
        "module_b.cardiovascular",
        "module_b.eye",
        "module_b.neuropathy",
        "module_b.kidney",
        "module_b.cardiovascular_survival",
        "module_c.readmit_30d",
    }
    assert by["module_b.kidney_reduced"]["role"] == "primary"
    assert by["module_b.kidney"]["role"] == "research"
    assert by["module_b.kidney"]["served_by_default"] is False
    assert by["module_b.cardiovascular_survival"]["role"] == "exploratory"
    assert set(by["module_c.readmit_30d"]["thresholds"]) == {"primary", "capacity"}
    assert "roc_auc" in by["module_a.elevated_risk"]["validation"]


def test_test_metrics_come_from_the_dashboard(client: TestClient) -> None:
    index = json.loads((ROOT / "reports/evaluation/dashboard/index.json").read_text("utf-8"))
    expected = {m["id"]: m["test_roc_auc"] for m in index["models"]}
    for m in client.get(f"{API}/models").json()["models"]:
        if m["id"] in expected:
            assert m["test"]["roc_auc"] == expected[m["id"]]


def test_evaluation_and_global_explanation_files(client: TestClient) -> None:
    for mid in ("module_c.readmit_30d", "module_b.kidney_reduced"):
        r = client.get(f"{API}/models/{mid}/evaluation")
        assert r.status_code == 200
        on_disk = json.loads((ROOT / f"reports/evaluation/dashboard/{mid}.json").read_text("utf-8"))
        assert r.json() == on_disk
        assert {"curves", "calibration", "confusion_matrices", "subgroups"} <= set(r.json())
        g = client.get(f"{API}/models/{mid}/explanations/global")
        assert g.status_code == 200 and g.json()["model_id"] == mid


def test_unknown_and_malformed_model_ids(client: TestClient) -> None:
    assert (
        client.get(f"{API}/models/module_b.cardiovascular_survival/evaluation").status_code == 404
    )
    assert client.get(f"{API}/models/module_a.nope/explanations/global").status_code == 404
    assert client.get(f"{API}/models/..%2F..%2Fsecrets/evaluation").status_code in (404, 422)
    assert client.get(f"{API}/models/MODULE_A.x/evaluation").status_code == 422
