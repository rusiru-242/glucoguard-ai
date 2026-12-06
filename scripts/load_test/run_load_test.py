"""Run the Phase 11 load test and write reports/api/load_test.md (+ load_test.json).

    python scripts/load_test/run_load_test.py            # about 12 minutes
    python scripts/load_test/run_load_test.py --quick    # short smoke run (not for the report)

Starts its own API (scripts/run_api.py, one uvicorn process, process-pool job workers) on a
throw-away SQLite database under var/loadtest/ on port 8780, so it never touches a configured
external database or a running dev server. Locust (scripts/load_test/locustfile.py) then runs:

1. combined report, 10 / 25 / 50 concurrent users (1-3 s think time), rate limiting OFF;
2. batch uploads of 1,000-row combined files, 1 / 3 / 5 concurrent users, rate limiting OFF;
3. combined report, 25 users with the DEFAULT rate limits ON (all Locust users share one client
   address, so this shows 429 behaviour, not capacity).

Numbers depend on the machine; the report records it. Research prototype - fictional inputs only.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LOCUSTFILE = Path(__file__).with_name("locustfile.py")
PORT = 8780
HOST = f"http://127.0.0.1:{PORT}"
WORK = ROOT / "var" / "loadtest"

SCENARIOS: list[dict[str, Any]] = [
    {"name": "combined-10", "user": "CombinedUser", "users": 10, "seconds": 60, "limits": False},
    {"name": "combined-25", "user": "CombinedUser", "users": 25, "seconds": 60, "limits": False},
    {"name": "combined-50", "user": "CombinedUser", "users": 50, "seconds": 60, "limits": False},
    {"name": "batch-1", "user": "BatchUser", "users": 1, "seconds": 90, "limits": False},
    {"name": "batch-3", "user": "BatchUser", "users": 3, "seconds": 120, "limits": False},
    {"name": "batch-5", "user": "BatchUser", "users": 5, "seconds": 150, "limits": False},
    {
        "name": "combined-25-limited",
        "user": "CombinedUser",
        "users": 25,
        "seconds": 60,
        "limits": True,
    },
]


def start_api(limits: bool) -> subprocess.Popen[bytes]:
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "jobs").mkdir(parents=True)
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{(WORK / 'load.db').as_posix()}",
        "DATABASE_URL_DIRECT": "",
        "AUTO_MIGRATE": "true",
        "API_KEY": "",
        "JOBS_DIR": str(WORK / "jobs"),
        "JOB_EXECUTOR": "process",
        "JOB_WORKERS": "2",
        "RATE_LIMIT_ENABLED": "true" if limits else "false",
        "LOG_LEVEL": "WARNING",
        "GLUCOGUARD_ENV": "development",
    }
    proc = subprocess.Popen(
        [sys.executable, "scripts/run_api.py", "--no-reload", "--port", str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=(WORK / "api.log").open("wb"),
        stderr=subprocess.STDOUT,
    )
    end = time.monotonic() + 120
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"{HOST}/api/v1/ready", timeout=2) as r:  # noqa: S310
                if json.load(r).get("ready"):
                    return proc
        except OSError:
            time.sleep(1)
    proc.terminate()
    raise RuntimeError("API did not become ready; see var/loadtest/api.log")


def stop_api(proc: subprocess.Popen[bytes]) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_locust(sc: dict[str, Any], quick: bool) -> list[dict[str, str]]:
    prefix = WORK / f"locust_{sc['name']}"
    seconds = 15 if quick else sc["seconds"]
    users = sc["users"]
    cmd = [
        sys.executable, "-m", "locust", "-f", str(LOCUSTFILE), "--headless",
        "-u", str(users), "-r", str(max(1, users // 5)), "-t", f"{seconds}s",
        "--host", HOST, "--csv", str(prefix), "--only-summary", "--stop-timeout", "120",
        sc["user"],
    ]  # fmt: skip
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    subprocess.run(cmd, cwd=ROOT, env=env, check=False, capture_output=True)
    with Path(f"{prefix}_stats.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    failures = Path(f"{prefix}_failures.csv")
    errors = []
    if failures.exists():
        with failures.open(encoding="utf-8") as fh:
            errors = list(csv.DictReader(fh))
    for r in rows:
        r["_errors"] = json.dumps([e["Error"] for e in errors if e["Name"] == r["Name"]][:3])
    return rows


def _row(r: dict[str, str]) -> dict[str, Any]:
    n = int(r["Request Count"])
    f = int(r["Failure Count"])
    return {
        "name": r["Name"],
        "type": r["Type"],
        "requests": n,
        "failures": f,
        "error_rate": round(f / n, 4) if n else 0.0,
        "p50_ms": float(r["50%"]),
        "p95_ms": float(r["95%"]),
        "p99_ms": float(r["99%"]),
        "max_ms": round(float(r["Max Response Time"]), 1),
        "rps": round(float(r["Requests/s"]), 2),
        "errors": json.loads(r["_errors"]),
    }


def report(results: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    lines = [
        "# API load test",
        "",
        "Research prototype - not a clinical diagnosis tool. Fictional example inputs only.",
        "",
        f"Generated by `scripts/load_test/run_load_test.py` on {meta['date']} (commit "
        f"`{meta['commit'][:7]}`). Machine: {meta['platform']}, {meta['cpus']} logical CPUs, "
        f"Python {meta['python']}. One uvicorn process; batch jobs in a process pool of 2 "
        "workers; SQLite. Locust runs on the same machine, so it competes with the API for CPU: "
        "treat the numbers as a lower bound for this machine and a relative guide only.",
        "",
        "Latencies are in milliseconds; p50 / p95 / p99 are Locust's percentiles over the run.",
        "",
    ]
    sections = [
        ("Combined A+B+C report (with explanations), rate limiting off", "combined-"),
        ("Batch uploads, 1,000-row combined file (explain=high_risk), rate limiting off", "batch-"),
        ("Combined report with the default rate limits on", "combined-25-limited"),
    ]
    for title, prefix in sections:
        lines += [f"## {title}", ""]
        lines += [
            "| Scenario | Users | Request | Requests | Errors | p50 | p95 | p99 | Max | Req/s |",
            "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for res in results:
            name = res["scenario"]["name"]
            if not name.startswith(prefix) or (prefix == "combined-" and "limited" in name):
                continue
            for r in res["rows"]:
                if r["name"] == "Aggregated":
                    continue
                lines.append(
                    f"| {name} | {res['scenario']['users']} | {r['name']} | {r['requests']} | "
                    f"{r['failures']} ({100 * r['error_rate']:.1f} %) | {r['p50_ms']:.0f} | "
                    f"{r['p95_ms']:.0f} | {r['p99_ms']:.0f} | {r['max_ms']:.0f} | {r['rps']} |"
                )
        lines.append("")
    errs = [
        (res["scenario"]["name"], r["name"], e)
        for res in results
        for r in res["rows"]
        for e in r["errors"]
    ]
    lines += ["## Errors", ""]
    if errs:
        lines += [f"- {s} / {n}: `{e}`" for s, n, e in errs]
    else:
        lines.append("None.")
    lines += [
        "",
        "## Notes",
        "",
        "- Rate limiting was switched off (`RATE_LIMIT_ENABLED=false`) for the capacity runs: every"
        " Locust user shares one client address, so the per-client limit (120 requests/min, 10"
        " uploads/min by default) would otherwise cap the whole test. The limited run shows that"
        " excess requests get 429 with `Retry-After` and that admitted requests are unaffected.",
        "- The batch end-to-end time (`JOB` rows) runs from upload to finished download, including"
        " 1 s polling intervals.",
        "- Individual-endpoint latencies without network overhead are in reports/api/latency.json"
        " (Phase 09).",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="15 s per scenario; does not write")
    args = ap.parse_args(argv)
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpus": os.cpu_count(),
    }
    results = []
    for sc in SCENARIOS:
        print(f"scenario {sc['name']} ...", flush=True)
        proc = start_api(sc["limits"])
        try:
            rows = [_row(r) for r in run_locust(sc, args.quick)]
        finally:
            stop_api(proc)
        results.append({"scenario": sc, "rows": rows})
        for r in rows:
            print(
                f"  {r['name']}: n={r['requests']} err={r['failures']} p50={r['p50_ms']}"
                f" p95={r['p95_ms']}",
                flush=True,
            )
    if args.quick:
        return 0
    out = ROOT / "reports" / "api"
    (out / "load_test.json").write_text(
        json.dumps({"meta": meta, "results": results}, indent=2) + "\n", encoding="utf-8"
    )
    (out / "load_test.md").write_text(report(results, meta), encoding="utf-8")
    print("wrote reports/api/load_test.md and load_test.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
