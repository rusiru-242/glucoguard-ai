"""Phase 10: generate the frontend test fixtures from the real API (nothing is hand-written).

    python scripts/export_frontend_fixtures.py

Runs the API in-process on a throw-away SQLite database (thread job executor, temporary jobs
folder; Neon is never used) and writes, under frontend/src/test/fixtures/:

- ``batch_job.json``, ``batch_summary.json``, ``batch_results.csv`` - one combined batch job over
  a few fictional rows built from the OpenAPI request examples (diagnosed with an encounter,
  diagnosed without one, undiagnosed adult, an out-of-range row, a row with core fields missing);
- ``combined_undiagnosed.json`` - ``POST /predict/combined`` for the undiagnosed example
  (Module A ok, Module B and C not applicable);
- ``complications_research.json`` - ``POST /predict/complications`` with the research and
  exploratory models, for the report's Research view;
- ``limits_default.json``, ``limits_render_free.json`` - ``GET /limits`` with the default
  settings and with RUNTIME_PROFILE=render-free (no .env file read for these two).

Re-run after any model or backend change (as with scripts/generate_api_examples.py).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import io  # noqa: E402
import json  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
from typing import Any  # noqa: E402

import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas import examples as ex  # noqa: E402
from backend.app.services.templates import columns, flatten_combined  # noqa: E402

OUT = ROOT / "frontend" / "src" / "test" / "fixtures"
API = "/api/v1"


def _rows() -> pd.DataFrame:
    full = flatten_combined(ex.COMBINED)
    no_encounter = flatten_combined(
        {k: v for k, v in ex.COMBINED.items() if k != "hospital_encounter"}
    )
    undiagnosed = flatten_combined(ex.COMBINED_UNDIAGNOSED)
    out_of_range = {**undiagnosed, "age_years": 300}
    missing_core = {
        "patient_id": None,
        "age_years": 50,
        "sex": "female",
        "diagnosed_diabetes": False,
    }
    rows = [
        {**full, "patient_id": "demo-001"},
        {**no_encounter, "patient_id": "demo-002"},
        {**undiagnosed, "patient_id": "demo-003"},
        {**out_of_range, "patient_id": "demo-004"},
        {**missing_core, "patient_id": "demo-005"},
    ]
    return pd.DataFrame(rows, columns=columns("combined"))


def _write(name: str, data: Any) -> None:
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8", newline="")
    else:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")


def _limits(tmp: str) -> None:
    """GET /limits needs no models: an app without its startup (lifespan) answers it."""
    for name, profile in (("default", "default"), ("render_free", "render-free")):
        settings = Settings(
            _env_file=None,
            database_url=f"sqlite:///{Path(tmp, 'limits.db').as_posix()}",
            project_root=ROOT,
            runtime_profile=profile,
        )
        r = TestClient(create_app(settings)).get(f"{API}/limits")
        r.raise_for_status()
        _write(f"limits_{name}.json", r.json())


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        _limits(tmp)
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp, 'fixtures.db').as_posix()}",
            database_url_direct=None,
            project_root=ROOT,
            job_executor="thread",
            jobs_dir=Path(tmp, "jobs"),
            api_key=None,
        )
        with TestClient(create_app(settings)) as client:
            r = client.post(
                f"{API}/predict/combined", json=ex.COMBINED_UNDIAGNOSED, params={"explain": True}
            )
            r.raise_for_status()
            _write("combined_undiagnosed.json", r.json())

            r = client.post(
                f"{API}/predict/complications",
                json=ex.COMPLICATIONS,
                params={
                    "explain": True,
                    "include_exploratory": True,
                    "include_research_models": True,
                },
            )
            r.raise_for_status()
            _write("complications_research.json", r.json())

            buf = io.StringIO()
            _rows().to_csv(buf, index=False)
            files = {"file": ("fixture.csv", buf.getvalue().encode(), "text/csv")}
            r = client.post(f"{API}/batch/combined", files=files, params={"explain": "all"})
            r.raise_for_status()
            job_id = r.json()["job_id"]
            for _ in range(600):
                job = client.get(f"{API}/batch/jobs/{job_id}").json()
                if job["status"] in ("done", "failed"):
                    break
                time.sleep(0.1)
            if job["status"] != "done":
                raise SystemExit(f"fixture job did not finish: {job['status']}")
            stable = "00000000000040008000000000000001"  # stable id for the mocks
            summary = client.get(f"{API}/batch/jobs/{job_id}/summary").json()
            _write("batch_job.json", json.loads(json.dumps(job).replace(job_id, stable)))
            _write("batch_summary.json", json.loads(json.dumps(summary).replace(job_id, stable)))
            res = client.get(f"{API}/batch/jobs/{job_id}/results", params={"format": "csv"})
            res.raise_for_status()
            _write("batch_results.csv", res.text)


if __name__ == "__main__":
    main()
