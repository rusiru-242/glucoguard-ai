"""Upload the render-free profile's heaviest allowed batch and wait for it (CI memory job).

    python deploy/ci/worst_case_batch.py http://127.0.0.1:10000 --rows 200

200 copies of example patient P4 (demo_data/super_cases.json: high readmission risk and all
four complications elevated) as a combined CSV with explain=high_risk, so every row gets every
explanation, the Module C forest SHAP included. 200 rows is the profile's high_risk cap.
Exits 1 unless the job finishes ``done``. Fictional patient only. Research prototype - not for
clinical diagnosis.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.measure_runtime import super_case_csv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base_url")
    ap.add_argument("--rows", type=int, default=200)
    ap.add_argument("--case", default="P4")
    ap.add_argument("--timeout", type=float, default=900.0)
    args = ap.parse_args(argv)
    base = args.base_url.rstrip("/") + "/api/v1"
    boundary = uuid.uuid4().hex
    body = (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="worst_case.csv"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode()
        + super_case_csv(args.case, args.rows)
        + f"\r\n--{boundary}--\r\n".encode()
    )
    req = urllib.request.Request(
        f"{base}/batch/combined?explain=high_risk",
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - http(s) only
        job_id = json.loads(r.read())["job_id"]
    job: dict[str, object] = {}
    while time.monotonic() - t0 < args.timeout:
        with urllib.request.urlopen(f"{base}/batch/jobs/{job_id}", timeout=60) as r:  # noqa: S310
            job = json.loads(r.read())
        if job.get("status") in ("done", "failed"):
            break
        time.sleep(2)
    took = time.monotonic() - t0
    print(
        f"worst-case batch: {args.rows} x {args.case}, explain=high_risk -> {job.get('status')}"
        f" in {took:.1f} s"
    )
    return 0 if job.get("status") == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
