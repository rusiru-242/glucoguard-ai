"""Phase 09: API latency with the real models (in-process, no network).

    python scripts/measure_api_latency.py [--repeats 20] [--batch-rows 1000]

Measures, through the FastAPI app (TestClient; process-pool job runner as in deployment):

- startup: app lifespan (migrations, model loading with hash checks, explainer warm-up);
- individual endpoints, explain on and off: median and 95th percentile over ``--repeats`` calls
  after 3 warm-up calls;
- batch jobs of ``--batch-rows`` rows per module and explain mode: upload -> ``done`` wall time,
  after one untimed warm-up job (the pool's workers load the models on their first job). Each
  entry keeps the job summary: ``high_risk`` time depends on how many rows are high risk.

Inputs are the fictional request examples (backend/app/schemas/examples.py); batch rows repeat
them with seeded variation in age (latency does not depend on the clinical content). Writes
reports/api/latency.json. Numbers depend on the machine.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import statistics  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
from typing import Any  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import API_PREFIX, Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas import examples as ex  # noqa: E402
from backend.app.services.templates import flatten_combined  # noqa: E402

INDIVIDUAL = {
    "early-detection": ex.EARLY_DETECTION,
    "complications": ex.COMPLICATIONS,
    "readmission": ex.READMISSION,
    "combined": ex.COMBINED,
}
BATCH_EXPLAIN = {
    "early-detection": ["none", "high_risk", "all"],
    "complications": ["none", "high_risk", "all"],
    "readmission": ["none", "high_risk", "all"],
    "combined": ["none", "high_risk"],
}


def _ms(xs: list[float]) -> dict[str, float]:
    xs = sorted(x * 1000 for x in xs)
    p95 = xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]
    return {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(p95, 1)}


def _rows(module: str, n: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    if module == "combined":
        base = [flatten_combined(ex.COMBINED), flatten_combined(ex.COMBINED_UNDIAGNOSED)]
    else:
        base = [INDIVIDUAL[module]]
    rows = []
    for i in range(n):
        r = dict(base[i % len(base)])
        r["patient_id"] = f"lat-{i}"
        if r.get("age_years") is not None:
            r["age_years"] = int(rng.integers(30, 80))
        rows.append(r)
    return pd.DataFrame(rows)


def _run_batch(
    client: TestClient,
    module: str,
    frame: pd.DataFrame | None,
    mode: str,
    content: bytes | None = None,
) -> tuple[float, dict[str, Any], dict[str, Any]]:
    """Upload, wait for the job, return (wall seconds, job status, job summary)."""
    if content is None:
        assert frame is not None
        content = frame.to_csv(index=False).encode("utf-8")
    s = time.perf_counter()
    r = client.post(
        f"{API_PREFIX}/batch/{module}",
        files={"file": ("rows.csv", io.BytesIO(content), "text/csv")},
        params={"explain": mode},
    )
    r.raise_for_status()
    jid = r.json()["job_id"]
    while True:
        job = client.get(f"{API_PREFIX}/batch/jobs/{jid}").json()
        if job["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    wall = time.perf_counter() - s
    if job["status"] != "done":
        raise RuntimeError(f"{module} {mode}: {job['failure_reason']}")
    summ = client.get(f"{API_PREFIX}/batch/jobs/{jid}/summary").json()
    return wall, job, summ


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--batch-rows", type=int, default=1000)
    args = ap.parse_args()
    out: dict[str, Any] = {
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpus": os.cpu_count(),
        },
        "settings": {"job_executor": "process", "job_workers": 2, "batch_chunk_rows": 1000},
        "note": "In-process TestClient (no network). Numbers depend on the machine.",
    }
    # Windows: job worker processes may still hold the SQLite file for a moment at exit
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp, 'latency.db').as_posix()}",
            database_url_direct=None,  # never migrate a .env (e.g. Neon) database
            jobs_dir=Path(tmp, "jobs"),
            auto_migrate=True,
            project_root=ROOT,
            api_key=None,
            job_executor="process",
            job_workers=2,
            explain_all_max_rows_c=max(1000, args.batch_rows),
        )
        app = create_app(settings)
        t0 = time.perf_counter()
        with TestClient(app) as client:
            out["startup_s"] = round(time.perf_counter() - t0, 2)
            ind: dict[str, Any] = {}
            for module, body in INDIVIDUAL.items():
                for explain in (True, False):
                    url = f"{API_PREFIX}/predict/{module}"
                    for _ in range(3):
                        client.post(url, json=body, params={"explain": explain}).raise_for_status()
                    times = []
                    for _ in range(args.repeats):
                        s = time.perf_counter()
                        client.post(url, json=body, params={"explain": explain}).raise_for_status()
                        times.append(time.perf_counter() - s)
                    ind[f"{module} explain={str(explain).lower()}"] = _ms(times)
                    print(module, explain, ind[f"{module} explain={str(explain).lower()}"])
            out["individual"] = {"repeats": args.repeats, "results": ind}

            bat: dict[str, Any] = {}
            _run_batch(client, "early-detection", _rows("early-detection", 50), "none")  # warm-up
            for module, modes in BATCH_EXPLAIN.items():
                content = _rows(module, args.batch_rows).to_csv(index=False).encode("utf-8")
                for mode in modes:
                    wall, job, summ = _run_batch(client, module, None, mode, content)
                    bat[f"{module} explain={mode}"] = {
                        "rows": args.batch_rows,
                        "wall_s": round(wall, 2),
                        "counts": job["counts"],
                        "summary": summ["summary"],
                    }
                    print(module, mode, bat[f"{module} explain={mode}"]["wall_s"], "s")
            out["batch"] = bat
        path = ROOT / "reports" / "api" / "latency.json"  # before the temp dir is removed
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
