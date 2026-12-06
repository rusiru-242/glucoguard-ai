"""Shared helpers for the backend tests."""

from __future__ import annotations

import io
import time
from typing import Any

import pandas as pd
from fastapi.testclient import TestClient

API = "/api/v1"


def wait_job(client: TestClient, job_id: str, timeout: float = 120.0) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = client.get(f"{API}/batch/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise TimeoutError(job_id)


def upload(
    client: TestClient,
    module: str,
    content: bytes,
    name: str = "upload.csv",
    **params: Any,
) -> Any:
    return client.post(
        f"{API}/batch/{module}",
        files={"file": (name, content, "application/octet-stream")},
        params=params,
    )


def run_job(
    client: TestClient, module: str, content: bytes, name: str = "upload.csv", **params: Any
) -> dict[str, Any]:
    r = upload(client, module, content, name, **params)
    assert r.status_code == 202, r.json()
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "done", job
    return job


def app_state(client: TestClient) -> Any:
    """The app's ``state`` (sessions, jobs_dir, runner, records)."""
    return client.app.state  # type: ignore[attr-defined]


def csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def xlsx_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    return buf.getvalue()


__all__ = ["API", "app_state", "csv_bytes", "run_job", "upload", "wait_job", "xlsx_bytes"]
