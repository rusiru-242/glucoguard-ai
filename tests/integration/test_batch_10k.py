"""A 10,000-row combined file end to end: upload -> done -> download (CSV and XLSX).

Rows are generated deterministically from the published fictional examples (varied ages,
measures, diagnosis, encounters, and 2 % invalid rows). Checks row order and counts, and that a
sample of rows equals the individual combined endpoint.
"""

from __future__ import annotations

import copy
import io
import time
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.schemas import examples as ex
from backend.app.services.templates import flatten_combined

pytestmark = [pytest.mark.requires_models, pytest.mark.slow]
API = "/api/v1"
N = 10_000
SAMPLE = 30


def _records(n: int, seed: int = 11) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    enc = ex.COMBINED["hospital_encounter"]
    out = []
    for i in range(n):
        diagnosed = bool(rng.random() < 0.5)
        base = copy.deepcopy(ex.COMBINED if diagnosed else ex.COMBINED_UNDIAGNOSED)
        base.pop("hospital_encounter", None)
        base["patient_id"] = f"r{i:05d}"
        sbp = int(rng.integers(100, 175))
        base["demographics"]["age_years"] = int(rng.integers(20, 86))
        base["measurements"].update(
            bmi=round(float(rng.uniform(18, 45)), 1),
            waist_cm=int(rng.integers(70, 140)),
            systolic_bp=sbp,
            diastolic_bp=sbp - int(rng.integers(35, 60)),
        )
        if diagnosed:
            base["labs"]["hba1c"] = round(float(rng.uniform(5.5, 11.5)), 1)
        if rng.random() < 0.4:
            base["hospital_encounter"] = {
                **enc,
                "time_in_hospital": int(rng.integers(1, 15)),
                "num_medications": int(rng.integers(1, 40)),
                "number_inpatient": int(rng.integers(0, 6)),
            }
        if rng.random() < 0.02:
            base["measurements"]["bmi"] = 200  # invalid for A and B
        out.append(base)
    return out


def _wait(client: TestClient, job_id: str, timeout: float = 600) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = client.get(f"{API}/batch/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.5)
    raise TimeoutError(job_id)


def test_10k_combined_batch(real_client: TestClient) -> None:
    records = _records(N)
    frame = pd.DataFrame([flatten_combined(r) for r in records])
    content = frame.to_csv(index=False).encode("utf-8")

    start = time.monotonic()
    r = real_client.post(
        f"{API}/batch/combined",
        files={"file": ("big.csv", content, "text/csv")},
        params={"explain": "none"},
    )
    assert r.status_code == 202, r.text[:300]
    assert r.json()["rows"] == N
    job = _wait(real_client, r.json()["job_id"])
    elapsed = time.monotonic() - start
    assert job["status"] == "done", job
    assert job["rows_done"] == N and job["progress"] == 100.0
    print(f"10,000-row combined batch: {elapsed:.1f} s")

    csv = real_client.get(f"{API}/batch/jobs/{job['job_id']}/results")
    res = pd.read_csv(io.BytesIO(csv.content), dtype={"patient_id": str}, low_memory=False)
    assert len(res) == N
    assert res["patient_id"].tolist() == [r["patient_id"] for r in records]  # order kept
    assert res["row"].tolist() == sorted(res["row"].tolist())
    # every row has a status for A and B; C only where an encounter was given
    assert res["a_status"].notna().all() and res["b_status"].notna().all()
    has_enc = np.array(["hospital_encounter" in r for r in records])
    assert (res.loc[~has_enc, "c_status"] == "not_applicable").all()
    invalid = np.array([r["measurements"]["bmi"] == 200 for r in records])
    assert (res.loc[invalid, "a_status"] == "invalid").all()
    counts = job["counts"]
    for code in ("A", "B", "C"):
        assert sum(counts[code].values()) == N, (code, counts[code])

    # a sample equals the individual combined endpoint (CSV values are rounded to 4 places)
    rng = np.random.default_rng(5)
    for i in sorted(rng.choice(N, size=SAMPLE, replace=False)):
        one = real_client.post(
            f"{API}/predict/combined", json=records[i], params={"explain": "false"}
        ).json()["modules"]
        row = res.iloc[i]
        assert row["a_status"] == one["early_detection"]["status"]
        assert row["b_status"] == one["complications"]["status"]
        if one["early_detection"]["status"] == "ok":
            assert row["a_probability"] == pytest.approx(
                one["early_detection"]["probability"], abs=1e-4
            )
        if one["complications"]["status"] == "ok":
            for k, v in one["complications"]["complications"].items():
                if v["status"] == "ok":
                    assert row[f"b_{k}_probability"] == pytest.approx(v["probability"], abs=1e-4)
        c = one.get("readmission")
        if c and c["status"] == "ok":
            assert row["c_probability"] == pytest.approx(c["probability"], abs=1e-4)
            assert row["c_risk_category"] == c["risk_category"]

    xlsx = real_client.get(f"{API}/batch/jobs/{job['job_id']}/results", params={"format": "xlsx"})
    book = pd.read_excel(io.BytesIO(xlsx.content), sheet_name=None)
    assert len(book["results"]) == N
    assert "not a clinical diagnosis" in book["about"]["note"].iloc[0].lower()
