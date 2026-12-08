"""Batch upload -> job -> status -> summary -> results, against the predictors' predict_batch."""

from __future__ import annotations

import io
import json
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.config import Settings
from backend.app.db.models import AuditLog, BatchJob, PredictionRecord, utcnow
from backend.app.jobs import worker
from backend.app.jobs.runner import RESTART_REASON, cleanup_expired
from backend.app.schemas import examples as ex
from backend.app.services import batch as batch_service
from backend.app.services.disclaimer import PUBLIC_DEMO_NOTICE
from backend.app.services.registry import ModelRegistry, ModulePaths
from backend.app.services.templates import flatten_combined
from shared.utilities.io import read_table
from tests.backend.conftest import make_client
from tests.backend.helpers import API, csv_bytes, run_job, upload, wait_job, xlsx_bytes

A_ROWS = [
    {**ex.EARLY_DETECTION, "patient_id": "a1"},
    {**ex.EARLY_DETECTION, "patient_id": "a2", "bmi": 500},  # invalid
    {**ex.EARLY_DETECTION, "patient_id": "a3", "diagnosed_diabetes": True},  # not_applicable
    {**ex.EARLY_DETECTION, "patient_id": "a4", "systolic_bp": None},  # insufficient_data
    {**ex.EARLY_DETECTION, "patient_id": "a5", "age_years": 70, "bmi": 38, "waist_cm": 125},
]
B_ROWS = [
    {**ex.COMPLICATIONS, "patient_id": "b1"},
    {**ex.COMPLICATIONS, "patient_id": "b2", "hba1c": None},
    {**ex.COMPLICATIONS, "patient_id": "b3", "diagnosed_diabetes": False},
    {**ex.COMPLICATIONS, "patient_id": "b4", "diastolic_bp": 10},  # invalid
]
C_ROWS = [
    {**ex.READMISSION, "patient_id": "c1"},
    {
        **ex.READMISSION,
        "patient_id": "c2",
        "admission_type": "NULL",
        "max_glu_serum": "None",
        "A1Cresult": "None",
    },
    {**ex.READMISSION, "patient_id": "c3", "medical_specialty": "Dentistry"},  # invalid
    {**ex.READMISSION, "patient_id": "c4", "discharge_disposition": 13},  # hospice
    {**ex.READMISSION, "patient_id": "c5", "number_inpatient": 6, "number_emergency": 4},
]
ROWS = {"early-detection": A_ROWS, "complications": B_ROWS, "readmission": C_ROWS}


def _frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def _csv_roundtrip(df: pd.DataFrame) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(df.to_csv(index=False)), keep_default_na=True)


def _download(client: TestClient, job_id: str, fmt: str = "csv") -> pd.DataFrame:
    r = client.get(f"{API}/batch/jobs/{job_id}/results", params={"format": fmt})
    assert r.status_code == 200
    if fmt == "csv":
        assert r.headers["content-type"].startswith("text/csv")
        return pd.read_csv(io.BytesIO(r.content))
    assert "spreadsheetml" in r.headers["content-type"]
    book = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
    assert "Research prototype" in book["about"]["note"].iloc[0]
    return book["results"]


def _expected(
    reg: ModelRegistry,
    module: str,
    content: bytes,
    suffix: str,
    explain: str,
    tmp: Path,
    **opts: Any,
) -> pd.DataFrame:
    """What the predictor returns for the same file, read with the same safe reader."""
    path = tmp / f"expected{suffix}"
    path.write_bytes(content)
    df = read_table(path)
    pred: Any = {"early-detection": reg.a, "complications": reg.b, "readmission": reg.c}[module]
    return pred.predict_batch(df, explain=explain, **opts).results


@pytest.mark.parametrize("module", list(ROWS))
@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_golden_batch_explain_all(
    client: TestClient, registry: ModelRegistry, tmp_path: Path, module: str, fmt: str
) -> None:
    """explain=all == predictor top3; chunked (2 rows per chunk) == the whole file at once."""
    df = _frame(ROWS[module])
    content = csv_bytes(df) if fmt == "csv" else xlsx_bytes(df)
    job = run_job(client, module, content, f"in.{fmt}", explain="all")
    expected = _expected(registry, module, content, f".{fmt}", "top3", tmp_path)
    for dl in ("csv", "xlsx"):
        got = _download(client, job["job_id"], dl)
        pd.testing.assert_frame_equal(got, _csv_roundtrip(expected), check_dtype=False)
    assert job["rows_total"] == job["rows_done"] == len(df) and job["progress"] == 100.0


@pytest.mark.parametrize("module", list(ROWS))
def test_explain_none_and_high_risk(
    client: TestClient, registry: ModelRegistry, tmp_path: Path, module: str
) -> None:
    content = csv_bytes(_frame(ROWS[module]))
    none = _download(client, run_job(client, module, content, explain="none")["job_id"])
    expected = _expected(registry, module, content, ".csv", "none", tmp_path)
    pd.testing.assert_frame_equal(none, _csv_roundtrip(expected), check_dtype=False)
    assert not any(c.endswith("top_increasing") for c in none.columns)

    high = _download(client, run_job(client, module, content, explain="high_risk")["job_id"])
    full = _download(client, run_job(client, module, content, explain="all")["job_id"])
    assert list(high.columns) == list(full.columns)
    top = [c for c in full.columns if c.endswith(("top_increasing", "top_decreasing"))]
    pd.testing.assert_frame_equal(high.drop(columns=top), full.drop(columns=top), check_dtype=False)
    cats = registry.high_risk_categories()
    for c in top:
        prefix = (
            c[: -len("top_increasing")]
            if c.endswith("top_increasing")
            else c[: -len("top_decreasing")]
        )
        if module == "early-detection":
            mask = (
                full["recommend_lab_test"].eq(True)
                if prefix == "lab_test_"
                else full["risk_category"].eq(cats["A"])
            )
        elif module == "complications":
            mask = full[f"{prefix}risk_category"].eq(cats[f"B.{prefix[:-1]}"])
        else:
            mask = full["risk_category"].eq(cats["C"])
        assert list(high.loc[mask, c]) == list(full.loc[mask, c]), c
        assert high.loc[~mask, c].isna().all(), c


def test_mixed_rows_counts_errors_and_summary(client: TestClient) -> None:
    job = run_job(client, "early-detection", csv_bytes(_frame(A_ROWS)), explain="none")
    counts = job["counts"]
    assert counts["invalid"] == 1 and counts["not_applicable"] == 1
    assert counts["insufficient_data"] == 1 and counts["ok"] == 2
    es = job["errors_summary"]
    assert es["invalid_rows"] == 1 and es["first"][0]["row"] == 2
    summ = client.get(f"{API}/batch/jobs/{job['job_id']}/summary").json()
    a = summ["summary"]["modules"]["early_detection"]
    assert a["status"] == counts and sum(a["risk_category"].values()) == 2
    assert "Research prototype" in summ["disclaimer"]
    assert summ["model_versions"] == job["model_versions"]


def test_none_and_null_text_preserved(
    client: TestClient, registry: ModelRegistry, tmp_path: Path
) -> None:
    rows = [C_ROWS[1], {**C_ROWS[1], "patient_id": "NA"}]
    for fmt, content in (("csv", csv_bytes(_frame(rows))), ("xlsx", xlsx_bytes(_frame(rows)))):
        jid = run_job(client, "readmission", content, f"in.{fmt}", explain="none")["job_id"]
        raw = client.get(f"{API}/batch/jobs/{jid}/results").content
        (tmp_path / "res.csv").write_bytes(raw)
        res = read_table(tmp_path / "res.csv")  # the same safe reader keeps the ID "NA"
        assert list(res["status"]) == ["ok", "ok"]
        assert list(res["patient_id"]) == ["c2", "NA"]
        single = registry.c.predict_one(rows[0])
        assert float(res.loc[0, "probability"]) == pytest.approx(single["probability"], abs=1e-4)
    p = tmp_path / "x.csv"
    p.write_bytes(csv_bytes(_frame(rows)))
    read = read_table(p)
    assert read.loc[0, "admission_type"] == "NULL" and read.loc[0, "max_glu_serum"] == "None"


def test_combined_batch_routes_rows(client: TestClient, registry: ModelRegistry) -> None:
    rows = [flatten_combined(ex.COMBINED), flatten_combined(ex.COMBINED_UNDIAGNOSED)]
    job = run_job(client, "combined", csv_bytes(_frame(rows)), explain="none")
    res = _download(client, job["job_id"])
    assert list(res["a_status"]) == ["not_applicable", "ok"]
    assert list(res["b_status"]) == ["ok", "not_applicable"]
    assert list(res["c_status"]) == ["ok", "not_applicable"]
    assert (
        res.loc[1, "c_reasons"] == "no hospital_encounter given: Module C (readmission) was not run"
    )
    individual = client.post(
        f"{API}/predict/combined", json=ex.COMBINED, params={"explain": False}
    ).json()["modules"]
    assert res.loc[0, "c_probability"] == pytest.approx(
        individual["readmission"]["probability"], abs=1e-4
    )
    assert res.loc[1, "a_probability"] == pytest.approx(
        client.post(
            f"{API}/predict/combined", json=ex.COMBINED_UNDIAGNOSED, params={"explain": False}
        ).json()["modules"]["early_detection"]["probability"],
        abs=1e-4,
    )
    assert set(job["counts"]) == {"A", "B", "C"}
    summ = client.get(f"{API}/batch/jobs/{job['job_id']}/summary").json()["summary"]
    assert set(summ["modules"]) == {"early_detection", "complications", "readmission"}


def test_module_b_research_option(client: TestClient, registry: ModelRegistry) -> None:
    job = run_job(
        client,
        "complications",
        csv_bytes(_frame(B_ROWS)),
        explain="none",
        include_research_models=True,
    )
    res = _download(client, job["job_id"])
    assert any(c.startswith("kidney_full_") for c in res.columns)
    assert "module_b.kidney" in job["model_versions"]


# ---------------------------------------------------------------------- upload checks
def test_wrong_file_types_are_415(client: TestClient) -> None:
    good = csv_bytes(_frame(A_ROWS))
    xlsx = xlsx_bytes(_frame(A_ROWS))
    cases = [
        (good, "data.txt"),
        (xlsx, "data.csv"),
        (good, "data.xlsx"),
        (b"\x00\x01binary\x00", "data.csv"),
        (b"PK\x03\x04notreallyzip", "data.xlsx"),
    ]
    for content, name in cases:
        r = upload(client, "early-detection", content, name)
        assert r.status_code == 415, (name, r.json())
        assert r.headers["content-type"] == "application/problem+json"


def test_empty_and_unrecognised_files_are_422(client: TestClient) -> None:
    assert upload(client, "early-detection", b"").status_code == 422
    assert upload(client, "early-detection", b"age_years,sex\n").status_code == 422
    assert upload(client, "early-detection", b"foo,bar\n1,2\n").status_code == 422


def test_oversize_and_row_limit(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    content = csv_bytes(_frame(A_ROWS))
    with make_client(
        tmp_path / "size", module_paths, registry, max_upload_mb=len(content) / 2 / 1024 / 1024
    ) as c:
        r = upload(c, "early-detection", content)
        assert r.status_code == 413 and r.json()["title"]
    with make_client(tmp_path / "rows", module_paths, registry, max_batch_rows=4) as c:
        r = upload(c, "early-detection", content)
        assert r.status_code == 422 and "limit is 4" in r.json()["detail"]
        assert upload(c, "early-detection", csv_bytes(_frame(A_ROWS[:4]))).status_code == 202
    jobs = list((tmp_path / "rows" / "jobs").glob("*"))
    assert len(jobs) == 1  # the rejected upload left no file behind


def test_explain_all_cap_for_module_c(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, explain_all_max_rows_c=2) as c:
        r = upload(c, "readmission", csv_bytes(_frame(C_ROWS)), explain="all")
        assert r.status_code == 422 and "explain=all" in r.json()["title"]
        assert upload(c, "readmission", csv_bytes(_frame(C_ROWS))).status_code == 202
        assert (
            upload(c, "early-detection", csv_bytes(_frame(A_ROWS)), explain="all").status_code
            == 202
        )  # cap is for Module C only
        rows = [flatten_combined(ex.COMBINED)] * 3
        assert upload(c, "combined", csv_bytes(_frame(rows)), explain="all").status_code == 422
        rows = [flatten_combined(ex.COMBINED)] + [flatten_combined(ex.COMBINED_UNDIAGNOSED)] * 3
        assert upload(c, "combined", csv_bytes(_frame(rows)), explain="all").status_code == 202


def test_bad_query_values(client: TestClient) -> None:
    content = csv_bytes(_frame(A_ROWS))
    assert upload(client, "early-detection", content, explain="some").status_code == 422
    assert upload(client, "nope", content).status_code == 422
    assert client.get(f"{API}/batch/jobs/{'0' * 32}").status_code == 404
    assert client.get(f"{API}/batch/jobs/not-a-job").status_code == 422


# ---------------------------------------------------------------------- lifecycle
def test_status_transitions(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    submitted: list[str] = []
    monkeypatch.setattr(client.app.state.runner, "submit", submitted.append)  # type: ignore[attr-defined]
    r = upload(client, "early-detection", csv_bytes(_frame(A_ROWS)), explain="none")
    assert r.status_code == 202 and r.headers["location"].endswith(r.json()["job_id"])
    jid = r.json()["job_id"]
    assert submitted == [jid]
    job = client.get(f"{API}/batch/jobs/{jid}").json()
    assert job["status"] == "queued" and job["progress"] == 0 and job["started_at"] is None
    assert not job["results_available"]
    assert client.get(f"{API}/batch/jobs/{jid}/results").status_code == 409
    assert client.get(f"{API}/batch/jobs/{jid}/summary").status_code == 409

    seen: list[tuple[str, float]] = []
    real = batch_service.run_chunk

    def spy(*args: Any, **kwargs: Any) -> Any:
        j = client.get(f"{API}/batch/jobs/{jid}").json()
        seen.append((j["status"], j["progress"]))
        return real(*args, **kwargs)

    monkeypatch.setattr(batch_service, "run_chunk", spy)
    assert worker.process_job(jid) == "done"
    assert seen == [("running", 0.0), ("running", 40.0), ("running", 80.0)]  # 5 rows, chunks of 2
    job = client.get(f"{API}/batch/jobs/{jid}").json()
    assert job["status"] == "done" and job["progress"] == 100.0 and job["results_available"]
    assert job["started_at"] and job["finished_at"] and job["expires_at"]
    assert worker.process_job(jid) == "done"  # a second run is a no-op


def test_failed_job_stores_only_the_error_type(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("secret patient value 123.45")

    monkeypatch.setattr(batch_service, "run_chunk", boom)
    r = upload(client, "early-detection", csv_bytes(_frame(A_ROWS)))
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "failed"
    assert "RuntimeError" in job["failure_reason"] and "123.45" not in job["failure_reason"]
    assert client.get(f"{API}/batch/jobs/{job['job_id']}/results").status_code == 409


def test_restart_marks_unfinished_jobs_failed(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry) as c:
        c.app.state.runner.submit = lambda job_id: None  # type: ignore[attr-defined]
        jid = upload(c, "early-detection", csv_bytes(_frame(A_ROWS))).json()["job_id"]
        assert c.get(f"{API}/batch/jobs/{jid}").json()["status"] == "queued"
    with make_client(tmp_path, module_paths, registry) as c:
        job = c.get(f"{API}/batch/jobs/{jid}").json()
        assert job["status"] == "failed" and job["failure_reason"] == RESTART_REASON


def test_ttl_cleanup_deletes_results(client: TestClient) -> None:
    job = run_job(client, "early-detection", csv_bytes(_frame(A_ROWS)), explain="none")
    jid = job["job_id"]
    assert (
        client.get(f"{API}/batch/jobs/{jid}/results", params={"format": "xlsx"}).status_code == 200
    )
    state = client.app.state  # type: ignore[attr-defined]
    d = worker.job_dir(state.jobs_dir, jid)
    assert (d / worker.RESULTS_CSV).exists() and (d / worker.RESULTS_XLSX).exists()
    assert not list(d.glob("input.*"))  # input deleted after processing (STORE_INPUTS=false)
    assert cleanup_expired(state.sessions, state.jobs_dir) == 0  # not yet expired
    assert cleanup_expired(state.sessions, state.jobs_dir, utcnow() + timedelta(hours=25)) == 1
    assert not d.exists()
    after = client.get(f"{API}/batch/jobs/{jid}").json()
    assert after["status"] == "done" and not after["results_available"]
    for fmt in ("csv", "xlsx"):
        r = client.get(f"{API}/batch/jobs/{jid}/results", params={"format": fmt})
        assert r.status_code == 410
    assert client.get(f"{API}/batch/jobs/{jid}/summary").status_code == 200  # counts are kept
    with state.sessions() as s:
        assert s.scalars(select(PredictionRecord).where(PredictionRecord.job_id == jid)).all()
        assert s.get(BatchJob, jid).results_deleted_at is not None


def test_batch_rows_are_recorded_with_audit(client: TestClient) -> None:
    job = run_job(client, "readmission", csv_bytes(_frame(C_ROWS)), explain="none")
    with client.app.state.sessions() as s:  # type: ignore[attr-defined]
        recs = s.scalars(
            select(PredictionRecord).where(PredictionRecord.job_id == job["job_id"])
        ).all()
        assert sorted(r.row for r in recs if r.row is not None) == [1, 2, 3, 4, 5]
        assert all(r.inputs is None for r in recs)
    # the "JOB done" audit is written just after the job is marked done: wait for it
    want = {f"POST {API}/batch/{{module}}", "JOB done"}
    for _ in range(50):
        with client.app.state.sessions() as s:  # type: ignore[attr-defined]
            audits = s.scalars(select(AuditLog).where(AuditLog.job_id == job["job_id"])).all()
            if {a.endpoint for a in audits} >= want:
                break
        time.sleep(0.1)
    assert {a.endpoint for a in audits} >= want
    json.dumps([a.counts for a in audits])


def test_process_pool_mode(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, job_executor="process") as c:
        job = run_job(c, "early-detection", csv_bytes(_frame(A_ROWS)), explain="all")
        res = _download(c, job["job_id"])
        assert list(res["status"]) == ["ok", "invalid", "not_applicable", "insufficient_data", "ok"]
        assert np.isfinite(res.loc[0, "probability"])


def test_job_times_carry_a_utc_offset(client: TestClient) -> None:
    job = run_job(client, "early-detection", csv_bytes(_frame(A_ROWS[:1])), explain="none")
    for k in ("created_at", "started_at", "finished_at", "expires_at"):
        assert job[k].endswith(("Z", "+00:00")), (k, job[k])


@pytest.mark.parametrize("module", list(ROWS))
def test_public_demo_notice_in_downloads(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry, module: str
) -> None:
    """PUBLIC_DEMO=true: every downloaded row and the XLSX about sheet carry the notice; the
    prediction columns are those of a deployment without it, and the stored parquet is untouched."""
    content = csv_bytes(_frame(ROWS[module]))
    with make_client(tmp_path / "off", module_paths, registry) as c:
        plain = _download(c, run_job(c, module, content, explain="none")["job_id"])
    with make_client(tmp_path / "on", module_paths, registry, public_demo=True) as c:
        jid = run_job(c, module, content, explain="none")["job_id"]
        csv = _download(c, jid)
        r = c.get(f"{API}/batch/jobs/{jid}/results", params={"format": "xlsx"})
        book = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
        d = worker.job_dir(c.app.state.jobs_dir, jid)  # type: ignore[attr-defined]
        assert "notice" not in pd.read_parquet(d / worker.RESULTS_PARQUET).columns
    assert "notice" not in plain.columns
    for got in (csv, book["results"]):
        assert list(got.columns) == [*plain.columns, "notice"]
        assert (got["notice"] == PUBLIC_DEMO_NOTICE).all()
        pd.testing.assert_frame_equal(got.drop(columns="notice"), plain, check_dtype=False)
    notes = list(book["about"]["note"])
    assert notes[0] == PUBLIC_DEMO_NOTICE and "Research prototype" in notes[1]


def test_public_demo_is_off_by_default() -> None:
    assert Settings.model_fields["public_demo"].default is False  # not read from .env
