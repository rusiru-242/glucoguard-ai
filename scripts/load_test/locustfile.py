"""Locust scenarios for the GlucoGuard AI API (Phase 11 load test).

Run through scripts/load_test/run_load_test.py, which starts a throw-away API on SQLite and
writes reports/api/load_test.md. Payloads are the fictional examples published in the OpenAPI
document; nothing here is patient data.

- ``CombinedUser``: a clinician-style user requesting the combined A+B+C report (with
  explanations, as the web app does), thinking 1-3 s between requests. The four example
  profiles alternate so all modules and statuses are exercised.
- ``BatchUser``: uploads a 1,000-row combined CSV (explain=high_risk, the default), polls the
  job every second until done, then downloads the CSV results.
"""

from __future__ import annotations

import copy
import itertools
import time
from typing import Any

import pandas as pd
from locust import HttpUser, between, events, task

from backend.app.schemas import examples as ex
from backend.app.services.templates import flatten_combined

API = "/api/v1"
ENCOUNTER = ex.COMBINED["hospital_encounter"]
PROFILES: list[dict[str, Any]] = [
    ex.COMBINED,
    ex.COMBINED_UNDIAGNOSED,
    {k: v for k, v in ex.COMBINED.items() if k != "hospital_encounter"},
    {**ex.COMBINED_UNDIAGNOSED, "hospital_encounter": ENCOUNTER},
]


def batch_csv(rows: int = 1000) -> bytes:
    recs = []
    for i, base in zip(range(rows), itertools.cycle(PROFILES), strict=False):
        r = copy.deepcopy(base)
        r["patient_id"] = f"load-{i:05d}"
        r["demographics"]["age_years"] = 25 + i % 60
        recs.append(flatten_combined(r))
    return pd.DataFrame(recs).to_csv(index=False).encode("utf-8")


BATCH_FILE = batch_csv()


class CombinedUser(HttpUser):
    wait_time = between(1, 3)
    weight = 1

    def on_start(self) -> None:
        self._profiles = itertools.cycle(PROFILES)

    @task
    def combined_report(self) -> None:
        self.client.post(f"{API}/predict/combined", json=next(self._profiles), name="combined")


class BatchUser(HttpUser):
    wait_time = between(1, 2)
    weight = 1

    @task
    def batch_upload(self) -> None:
        start = time.perf_counter()
        r = self.client.post(
            f"{API}/batch/combined",
            files={"file": ("load.csv", BATCH_FILE, "text/csv")},
            name="batch upload (1,000 rows)",
        )
        if r.status_code != 202:
            return
        job_id = r.json()["job_id"]
        status = "queued"
        while status in ("queued", "running"):
            time.sleep(1)
            job = self.client.get(f"{API}/batch/jobs/{job_id}", name="batch status").json()
            status = job["status"]
        self.client.get(f"{API}/batch/jobs/{job_id}/results", name="batch results (csv)")
        events.request.fire(
            request_type="JOB",
            name="batch job end-to-end (1,000 rows)",
            response_time=(time.perf_counter() - start) * 1000,
            response_length=0,
            exception=None if status == "done" else RuntimeError(status),
            context={},
        )
