"""Module C artifact benchmark: friendly inputs reproduce the model; report/metadata updates."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from modules.hospital_outcome.prediction.predictor import ModuleCPredictor
from modules.hospital_outcome.training.benchmark import (
    MARK_START,
    apply_compression,
    friendly_records,
    measure,
    report_section,
    update_metadata,
    update_report,
)
from modules.hospital_outcome.training.data import (
    load_data_config,
    load_split,
    load_training_config,
)


@pytest.fixture()
def copy(models_dir: Path, project: Path, tmp_path: Path) -> tuple[Path, ModuleCPredictor]:
    dst = tmp_path / "models"
    shutil.copytree(models_dir, dst)
    return dst / "readmit_30d", ModuleCPredictor(dst, root=project)


def _val(project: Path) -> Any:
    return load_split("val", load_data_config(load_training_config()), project)


def test_friendly_records_reproduce_the_stored_features(
    copy: tuple[Path, ModuleCPredictor], project: Path
) -> None:
    _, pred = copy
    val = _val(project).head(100)
    res = pred.predict_batch(friendly_records(val)).results
    assert (res["status"] == "ok").all()
    direct = pred.m.model.predict_proba(val[pred.m.features])[:, 1]
    np.testing.assert_allclose(res["probability"].to_numpy(float), direct, atol=5e-5)


def test_measure_report_and_metadata(
    copy: tuple[Path, ModuleCPredictor], project: Path, tmp_path: Path
) -> None:
    mdir, pred = copy
    perf = measure(
        pred,
        mdir / "model.joblib",
        _val(project),
        n_batch=50,
        repeats={"load": 1, "one": 2, "batch": 1},
    )
    perf.update(compress_above_mb=200.0, compressed=False)
    assert perf["size_bytes"] > 0 and perf["predict_batch_50_seconds_median"] > 0
    update_metadata(mdir / "metadata.json", perf)
    meta = json.loads((mdir / "metadata.json").read_text(encoding="utf-8"))
    assert meta["artifact_performance"]["size_bytes"] == perf["size_bytes"]

    report = tmp_path / "report.md"
    report.write_text("# R\n\n## Concerns\n\n- x\n", encoding="utf-8")
    update_report(report, report_section(perf))
    update_report(report, report_section(perf))  # idempotent: replaces its own section
    text = report.read_text(encoding="utf-8")
    assert text.count(MARK_START) == 1 and text.index(MARK_START) < text.index("## Concerns")
    assert "not compressed" in text


def test_compression_keeps_predictions_and_updates_hash(
    copy: tuple[Path, ModuleCPredictor], project: Path
) -> None:
    mdir, pred = copy
    before = pred.predict_one(
        {k: v for k, v in friendly_records(_val(project).head(1)).iloc[0].items() if v is not None}
    )
    apply_compression(pred, mdir / "model.joblib", mdir / "metadata.json", 3)
    after_pred = ModuleCPredictor(mdir.parent, root=project)  # hash check passes
    after = after_pred.predict_one(
        {k: v for k, v in friendly_records(_val(project).head(1)).iloc[0].items() if v is not None}
    )
    assert before["probability"] == after["probability"]
