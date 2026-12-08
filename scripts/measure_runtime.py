"""Measure the deployed runtime with the real models (Phase 12): fetch, cold start, memory.

    python scripts/measure_runtime.py --app-dir <copy of the image's files> --frontend-dist <dist>
    python scripts/measure_runtime.py --app-dir <copy> --frontend-dist <dist> --profile render-free

``--profile render-free`` runs the API as Render's free plan would (RUNTIME_PROFILE=render-free:
batch jobs in a thread, lazy research models; no frontend) and replays the deployment smoke test
(one combined prediction with explanations) plus a 1,000-row combined batch (explain=none) and
200-row explain=high_risk batches; the result goes to reports/deploy/runtime_render_free.json.
The peak covers the whole run, sampled every 0.1 s.

Mirrors the container without Docker: ``--app-dir`` is a folder holding only what the image
holds (backend, modules, shared, configs, committed model JSON, served reports,
scripts/fetch_models.py; no datasets). The script installs the release bundle into it with
scripts/fetch_models.py, starts one uvicorn worker with the image's settings (process batch pool
of 1, EXPLAIN_WORKERS from --explain-workers, public demo on) on a SQLite file in a temporary
folder, and records:

- time to fetch and verify the bundle, and to re-check an installed bundle;
- cold start: process start to the first 200 from /ready;
- resident memory (RSS, summed over the API process and its children) at idle, and the peak
  while 1,000-row batch jobs run (combined explain=high_risk; Module C explain=all, the slowest).

Writes reports/deploy/runtime_local.json. RSS is the operating system's figure (Windows working
set on the dev machine) and differs from a Linux container's; the CI container job reports
docker stats for the fixture models. Never touches the configured database: both database URLs
are overridden. Research prototype - not for clinical diagnosis.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import contextlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402
from datetime import UTC, datetime  # noqa: E402
from typing import Any  # noqa: E402

import psutil  # noqa: E402

ROWS = 1000
JOBS = (("combined", "high_risk", ROWS), ("readmission", "all", ROWS))
#: the render-free profile's own limits: explain=none up to 1,000 rows, high_risk up to 200
FREE_JOBS = (
    ("combined", "none", ROWS),
    ("combined", "high_risk", 200),
    ("readmission", "high_risk", 200),
    ("combined", "high_risk", 200, "P4"),  # worst case: every row high risk, all explained
)


def super_case_csv(key: str, rows: int) -> bytes:
    """``rows`` copies of example patient ``key`` (demo_data/super_cases.json) as a combined CSV.

    P4 is high risk in Module C and elevated in all four complications, so explain=high_risk
    explains every model on every row (the forest SHAP included).
    """
    import csv
    import io

    from backend.app.services.templates import flatten_combined

    cases = json.loads((ROOT / "demo_data" / "super_cases.json").read_text(encoding="utf-8"))
    request = next(c["request"] for c in cases["cases"] if c["key"] == key)
    flat = flatten_combined(request)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(flat), lineterminator="\n")
    w.writeheader()
    for i in range(rows):
        w.writerow({**flat, "patient_id": f"{key}-{i}"})
    return buf.getvalue().encode("utf-8")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Server:
    def __init__(self, proc: subprocess.Popen[bytes], base: str) -> None:
        self.proc, self.base = proc, base

    def get(self, path: str, timeout: float = 30) -> tuple[int, bytes]:
        try:
            with urllib.request.urlopen(self.base + path, timeout=timeout) as r:  # noqa: S310
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def rss(self) -> int:
        try:
            root = psutil.Process(self.proc.pid)
            procs = [root, *root.children(recursive=True)]
        except psutil.NoSuchProcess:
            return 0
        total = 0
        for p in procs:
            with contextlib.suppress(psutil.NoSuchProcess):
                total += p.memory_info().rss
        return total

    def post_json(self, path: str, payload: Any) -> int:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310
                r.read()
                return int(r.status)
        except urllib.error.HTTPError as e:
            return int(e.code)

    def combined_example(self) -> dict[str, Any]:
        """The deployment smoke test's request: the OpenAPI example patient, explained."""
        spec = json.loads(self.get("/api/v1/openapi.json")[1])
        op = spec["paths"]["/api/v1/predict/combined"]["post"]
        body = op["requestBody"]["content"]["application/json"]["examples"]
        patient = body["diagnosed_with_encounter"]["value"]
        t0 = time.perf_counter()
        status = self.post_json("/api/v1/predict/combined?explain=true", patient)
        return {"status": status, "seconds": round(time.perf_counter() - t0, 2)}

    def processes(self) -> int:
        return 1 + len(psutil.Process(self.proc.pid).children(recursive=True))

    def batch(
        self, module: str, explain: str, rows: int, case: str | None = None
    ) -> dict[str, Any]:
        if case is not None:
            return self._run(module, explain, rows, super_case_csv(case, rows), case)
        status, template = self.get(f"/api/v1/templates/{module}.csv")
        if status != 200:
            raise RuntimeError(f"template {module}: HTTP {status}")
        header, row = template.decode("utf-8").splitlines()[:2]
        content = ("\n".join([header] + [row] * rows) + "\n").encode("utf-8")
        return self._run(module, explain, rows, content, None)

    def _run(
        self, module: str, explain: str, rows: int, content: bytes, case: str | None
    ) -> dict[str, Any]:
        boundary = "measureboundary"
        body = (
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="rows.csv"\r\n'
                "Content-Type: text/csv\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{boundary}--\r\n".encode()
        )
        req = urllib.request.Request(
            f"{self.base}/api/v1/batch/{module}?explain={explain}",
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        peak = [0]
        stop = threading.Event()

        def sample() -> None:
            while not stop.is_set():
                peak[0] = max(peak[0], self.rss())
                time.sleep(0.1)

        sampler = threading.Thread(target=sample)
        sampler.start()
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                job_id = json.loads(r.read())["job_id"]
            while True:
                job = json.loads(self.get(f"/api/v1/batch/jobs/{job_id}")[1])
                if job["status"] in ("done", "failed"):
                    break
                time.sleep(0.5)
        finally:
            stop.set()
            sampler.join()
        return {
            "module": module,
            "explain": explain,
            "rows": rows,
            "status": job["status"],
            "rows_from": f"example patient {case}" if case else "template example row",
            "seconds": round(time.perf_counter() - t0, 1),
            "peak_rss_mib": round(peak[0] / 2**20, 1),
        }


def fetch(python: str, app_dir: Path, url: str) -> dict[str, Any]:
    cmd = [python, "scripts/fetch_models.py", "--url", url]
    t0 = time.perf_counter()
    first = subprocess.run(cmd, cwd=app_dir, capture_output=True, text=True)
    t1 = time.perf_counter()
    again = subprocess.run(cmd, cwd=app_dir, capture_output=True, text=True)
    t2 = time.perf_counter()
    if first.returncode or again.returncode:
        raise RuntimeError(f"fetch_models failed:\n{first.stdout}{first.stderr}")
    return {
        "first_seconds": round(t1 - t0, 2),
        "first_output": first.stdout.strip().splitlines()[-1],
        "installed_check_seconds": round(t2 - t1, 2),
        "installed_check_output": again.stdout.strip().splitlines()[-1],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--app-dir", type=Path, required=True, help="copy of the image's files")
    ap.add_argument("--frontend-dist", type=Path, required=True)
    ap.add_argument("--bundle", type=Path, default=ROOT / "dist" / "glucoguard-models-v1.0.0.zip")
    ap.add_argument("--explain-workers", type=int, default=1)
    ap.add_argument("--profile", choices=("default", "render-free"), default="default")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    free = args.profile == "render-free"
    if args.out is None:
        name = "runtime_render_free.json" if free else "runtime_local.json"
        args.out = ROOT / "reports" / "deploy" / name
    app_dir = args.app_dir.resolve()
    if (app_dir / "datasets").exists():
        raise SystemExit("--app-dir must not contain datasets/ (the image has none)")
    python = sys.executable
    out: dict[str, Any] = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "server": "uvicorn, 1 worker (the image runs gunicorn with 1 uvicorn worker)",
        "settings": (
            {
                "RUNTIME_PROFILE": "render-free",
                "EXPLAIN_WORKERS": 1,
                "FRONTEND_DIST": "(none: API only, as on Render)",
                "PUBLIC_DEMO": True,
                "database": "SQLite (temporary folder)",
            }
            if free
            else {
                "JOB_EXECUTOR": "process",
                "JOB_WORKERS": 1,
                "EXPLAIN_WORKERS": args.explain_workers,
                "PUBLIC_DEMO": True,
                "database": "SQLite (temporary folder)",
            }
        ),
        "rss_note": "RSS summed over the API process and its children; OS-specific",
        "fetch": fetch(python, app_dir, args.bundle.resolve().as_uri()),
    }

    with tempfile.TemporaryDirectory(
        prefix="glucoguard_runtime_", ignore_cleanup_errors=True
    ) as tmp:
        db = f"sqlite:///{(Path(tmp) / 'runtime.db').as_posix()}"
        port = _free_port()
        env = {
            **os.environ,
            "GLUCOGUARD_ROOT": str(app_dir),
            "GLUCOGUARD_ENV": "production",
            "GLUCOGUARD_LOG_LEVEL": "WARNING",
            "DATABASE_URL": db,
            "DATABASE_URL_DIRECT": db,
            "AUTO_MIGRATE": "true",  # the temporary SQLite file only
            "EXPLAIN_WORKERS": "1" if free else str(args.explain_workers),
            "JOBS_DIR": str(Path(tmp) / "jobs"),
            "FRONTEND_DIST": "" if free else str(args.frontend_dist.resolve()),
            "CORS_ORIGINS": "",
            "PUBLIC_DEMO": "true",
            "STORE_INPUTS": "false",
            "RATE_LIMIT_ENABLED": "false",  # the measurement's own polling
            "API_KEY": "",
        }
        # values a developer's .env could hold must not leak into the measurement
        for key in (
            "JOB_EXECUTOR",
            "JOB_WORKERS",
            "MAX_BATCH_ROWS",
            "BATCH_EXPLAIN_DEFAULT",
            "EXPLAIN_HIGH_RISK_MAX_ROWS",
        ):
            env.pop(key, None)
        if free:
            env["RUNTIME_PROFILE"] = "render-free"  # the app dir holds no .env file
        else:
            env["RUNTIME_PROFILE"] = "default"
            env["JOB_EXECUTOR"] = "process"
            env["JOB_WORKERS"] = "1"
        cmd = [python, "-m", "uvicorn", "backend.app.main:create_app", "--factory"]
        cmd += ["--host", "127.0.0.1", "--port", str(port), "--workers", "1", "--no-access-log"]
        t0 = time.perf_counter()
        log = (Path(tmp) / "server.log").open("wb")
        proc = subprocess.Popen(cmd, cwd=app_dir, env=env, stdout=log, stderr=subprocess.STDOUT)
        server = Server(proc, f"http://127.0.0.1:{port}")
        try:
            while True:
                if proc.poll() is not None:
                    log.close()
                    tail = (Path(tmp) / "server.log").read_text("utf-8", "replace")[-2000:]
                    raise RuntimeError(f"server exited:\n{tail}")
                try:
                    if server.get("/api/v1/ready", 2)[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.2)
            out["cold_start_to_ready_seconds"] = round(time.perf_counter() - t0, 2)
            peak = [0]
            stop = threading.Event()

            def sample() -> None:
                while not stop.is_set():
                    peak[0] = max(peak[0], server.rss())
                    time.sleep(0.1)

            whole = threading.Thread(target=sample)
            whole.start()
            try:
                time.sleep(5)
                out["idle_rss_mib_after_start"] = round(server.rss() / 2**20, 1)
                if free:
                    out["combined_prediction_explained"] = server.combined_example()
                jobs = FREE_JOBS if free else JOBS
                out["batches"] = [server.batch(*job) for job in jobs]
                time.sleep(5)
                out["idle_rss_mib_after_batches"] = round(server.rss() / 2**20, 1)
                out["processes_after_batches"] = server.processes()
            finally:
                stop.set()
                whole.join()
            out["peak_rss_mib_whole_run"] = round(peak[0] / 2**20, 1)
        finally:
            for child in psutil.Process(proc.pid).children(recursive=True):
                child.kill()
            proc.kill()
            proc.wait(30)
            log.close()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
