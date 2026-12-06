"""No patient values in logs or audit_log; inputs stored only when STORE_INPUTS=true."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from sqlalchemy import select

from backend.app.db.models import AuditLog, BatchJob, PredictionRecord
from backend.app.schemas import examples as ex
from backend.app.services.registry import ModelRegistry, ModulePaths
from backend.app.services.templates import flatten_combined
from tests.backend.conftest import make_client
from tests.backend.helpers import API, app_state, csv_bytes, run_job

PID = "PSEUDO-ZQX-7731"
# distinctive values that must never reach a log line or the audit table
A_REC = {
    **ex.EARLY_DETECTION,
    "patient_id": PID,
    "bmi": 31.37,
    "waist_cm": 104.63,
    "systolic_bp": 137,
}
SECRETS = [PID, "31.37", "104.63"]


def _exercise(c: Any) -> str:
    assert c.post(f"{API}/predict/early-detection", json=A_REC).status_code == 200
    bad = {**A_REC, "diastolic_bp": 777}
    assert c.post(f"{API}/predict/early-detection", json=bad).status_code == 422
    combined = {
        **ex.COMBINED,
        "patient_id": PID,
        "measurements": {**ex.COMBINED["measurements"], "bmi": 31.37},
    }
    assert c.post(f"{API}/predict/combined", json=combined).status_code == 200
    rows = [A_REC, {**A_REC, "bmi": 999}]
    job = run_job(c, "early-detection", csv_bytes(pd.DataFrame(rows)), explain="all")
    run_job(c, "combined", csv_bytes(pd.DataFrame([flatten_combined(combined)])))
    return str(job["job_id"])


def _audit_text(c: Any) -> str:
    with app_state(c).sessions() as s:
        rows = s.scalars(select(AuditLog)).all()
        assert rows
        return " ".join(
            f"{a.endpoint} {a.request_id} {a.module} {a.status_code} {a.job_id} {a.rows} {a.counts}"
            for a in rows
        )


def test_no_patient_values_in_logs_or_audit(
    tmp_path: Path,
    module_paths: dict[str, ModulePaths],
    registry: ModelRegistry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    with make_client(tmp_path, module_paths, registry) as c:
        jid = _exercise(c)
        audit = _audit_text(c)
        with app_state(c).sessions() as s:
            records = s.scalars(select(PredictionRecord)).all()
            assert records and all(r.inputs is None for r in records)
            assert {r.patient_id for r in records} == {PID}  # pseudonymous ID only
            job = s.get(BatchJob, jid)
            assert job is not None
            job_text = f"{job.counts} {job.errors_summary} {job.summary} {job.failure_reason}"
    logs = "\n".join(r.getMessage() + " " + str(r.__dict__) for r in caplog.records)
    assert "request" in logs  # the access log ran
    for secret in SECRETS:
        assert secret not in logs, secret
        assert secret not in audit, secret
        assert secret not in job_text, secret
    log_file = list(tmp_path.glob("**/*.log"))
    for f in log_file:
        assert PID not in f.read_text(encoding="utf-8", errors="ignore")


def test_inputs_stored_only_when_enabled(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, store_inputs=True) as c:
        _exercise(c)
        with app_state(c).sessions() as s:
            records = s.scalars(select(PredictionRecord)).all()
            assert all(r.inputs is not None for r in records)
            single = next(r for r in records if r.job_id is None and r.module == "A")
            assert single.inputs is not None and single.inputs["bmi"] == 31.37
        inputs = list((tmp_path / "jobs").glob("*/input.csv"))
        assert len(inputs) == 2  # kept for audit only when STORE_INPUTS=true
