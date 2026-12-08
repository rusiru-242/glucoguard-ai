"""Smoke-test a running GlucoGuard AI deployment (the Docker image, a Space, a local server).

    python scripts/smoke_test_deploy.py https://<space>.hf.space
    python scripts/smoke_test_deploy.py http://127.0.0.1:7860 --wait-ready 300 --expect-demo-notice
    # API on Render, frontend on Vercel (two origins):
    python scripts/smoke_test_deploy.py https://<service>.onrender.com --wait-ready 180 \
        --frontend-url https://<project>-<scope>.vercel.app --expect-demo-notice
    # API only (no frontend check), with a 1,000-row batch:
    python scripts/smoke_test_deploy.py http://127.0.0.1:10000 --api-only --batch-rows 1000

Checks, in order: /health, /ready (all models loaded and hash-checked), /models, the frontend
root and an SPA route (frontend CSP; with --frontend-url on that host, whose CSP must allow the
API origin, plus a CORS check from that origin), the API security headers, one combined
prediction with the OpenAPI example patient, one batch job end to end (template -> upload ->
poll -> CSV download; --batch-rows repeats the template's row) and, last, a 429 with
Retry-After under a short burst. The burst uses up this client's request budget for about a
minute; skip it with --skip-burst.

Standard library only, so it runs anywhere Python 3.11 does. Sends only the fictional example
patient and the template's fictional row. Prints one PASS / FAIL line per check and exits 1 if
any check fails. Research prototype - not for clinical diagnosis.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

API = "/api/v1"
EXAMPLE = "diagnosed_with_encounter"  # OpenAPI example of POST /predict/combined
STATUSES = {"ok", "not_applicable", "insufficient_data", "invalid"}
API_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "cross-origin-opener-policy": "same-origin",
}


class CheckError(Exception):
    """A check's expectation was not met (message says which)."""


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))

    def text(self) -> str:
        return self.body.decode("utf-8")


@dataclass
class Client:
    base: str
    timeout: float = 30.0

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response:
        req = urllib.request.Request(
            self.base + path, data=body, method=method, headers=headers or {}
        )
        req.add_header("User-Agent", "glucoguard-smoke-test")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310 (http/s only)
                return Response(r.status, _lower(r.headers.items()), r.read())
        except urllib.error.HTTPError as e:  # 4xx / 5xx are results, not crashes
            return Response(e.code, _lower(e.headers.items()), e.read())

    def get(self, path: str) -> Response:
        return self.request("GET", path)

    def post_json(self, path: str, payload: Any) -> Response:
        return self.request(
            "POST",
            path,
            json.dumps(payload).encode("utf-8"),
            {"Content-Type": "application/json"},
        )

    def post_file(self, path: str, name: str, content: bytes) -> Response:
        boundary = uuid.uuid4().hex
        body = (
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: text/csv\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{boundary}--\r\n".encode()
        )
        return self.request(
            "POST", path, body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        )


def _lower(items: Any) -> dict[str, str]:
    return {k.lower(): v for k, v in items}


def expect(cond: bool, message: str) -> None:
    if not cond:
        raise CheckError(message)


def expect_status(r: Response, code: int, what: str) -> None:
    if r.status != code:
        snippet = r.body[:200].decode("utf-8", "replace")
        raise CheckError(f"{what}: HTTP {r.status}, expected {code} ({snippet})")


@dataclass
class Smoke:
    client: Client
    expect_demo_notice: bool = False
    job_timeout: float = 300.0
    burst_max: int = 400
    frontend_client: Client | None = None  # a separate frontend origin (e.g. Vercel)
    batch_rows: int = 0  # 0: the template as it is
    results: list[tuple[str, bool, str]] = field(default_factory=list)

    # ------------------------------------------------------------------ checks
    def health(self) -> str:
        r = self.client.get(f"{API}/health")
        expect_status(r, 200, "health")
        expect(r.json().get("status") == "ok", f"health body {r.json()}")
        return "status ok"

    def ready(self) -> str:
        r = self.client.get(f"{API}/ready")
        expect_status(r, 200, "ready")
        body = r.json()
        expect(body.get("ready") is True and body.get("models"), f"not ready: {body}")
        return f"{len(body['models'])} models loaded"

    def models(self) -> str:
        r = self.client.get(f"{API}/models")
        expect_status(r, 200, "models")
        models = r.json().get("models") or []
        expect(len(models) > 0, "empty model list")
        return f"{len(models)} models listed"

    def frontend(self) -> str:
        web = self.frontend_client or self.client
        root = web.get("/")
        expect_status(root, 200, "frontend /")
        expect(root.headers.get("content-type", "").startswith("text/html"), "/ is not HTML")
        expect(re.search(r"<div id=[\"']?root", root.text()) is not None, "/ is not the React app")
        csp = root.headers.get("content-security-policy", "")
        expect("script-src 'self'" in csp, f"frontend CSP missing or wrong: {csp!r}")
        expect("frame-ancestors 'none'" in csp, f"frontend CSP without frame-ancestors: {csp!r}")
        if self.frontend_client is not None:
            api = origin_of(self.client.base)
            connect = re.search(r"connect-src ([^;]*)", csp)
            expect(connect is not None and api in connect.group(1).split(), f"CSP {csp!r}")
            meta = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', root.text())
            expect(meta is not None and api in meta.group(1), "index.html <meta> CSP lacks API")
        spa = web.get("/assess")
        expect_status(spa, 200, "SPA route /assess")
        expect(spa.body == root.body, "SPA route /assess does not serve index.html")
        missing = web.get("/assets/smoke-test-missing.js")
        expect_status(missing, 404, "missing asset")
        where = "frontend host" if self.frontend_client is not None else "same origin"
        return f"/ and /assess serve the app ({where}); missing asset 404"

    def cors(self) -> str:
        assert self.frontend_client is not None
        origin = origin_of(self.frontend_client.base)
        r = self.client.request("GET", f"{API}/health", headers={"Origin": origin})
        expect(r.headers.get("access-control-allow-origin") == origin, f"no CORS for {origin}")
        pre = self.client.request(
            "OPTIONS",
            f"{API}/predict/combined",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        expect_status(pre, 200, "CORS preflight")
        other = self.client.request(
            "GET", f"{API}/health", headers={"Origin": "https://smoke-test.invalid"}
        )
        expect("access-control-allow-origin" not in other.headers, "CORS allows any origin")
        return f"{origin} allowed (simple + preflight); other origins refused"

    def headers(self) -> str:
        r = self.client.get(f"{API}/health")
        for k, v in API_HEADERS.items():
            expect(r.headers.get(k) == v, f"{k}: {r.headers.get(k)!r}, expected {v!r}")
        csp = r.headers.get("content-security-policy", "")
        expect("default-src 'none'" in csp, f"API CSP {csp!r}")
        expect("no-store" in r.headers.get("cache-control", ""), "API cache-control")
        expect("access-control-allow-origin" not in r.headers, "CORS header without an Origin")
        return "nosniff, no-referrer, DENY, COOP, CSP default-src 'none', no-store"

    def combined(self) -> str:
        spec = self.client.get(f"{API}/openapi.json")
        expect_status(spec, 200, "openapi.json")
        op = spec.json()["paths"][f"{API}/predict/combined"]["post"]
        patient = op["requestBody"]["content"]["application/json"]["examples"][EXAMPLE]["value"]
        r = self.client.post_json(f"{API}/predict/combined", patient)
        expect_status(r, 200, "combined prediction")
        body = r.json()
        mods = body.get("modules") or {}
        expect(set(mods) == {"early_detection", "complications", "readmission"}, f"modules {mods}")
        statuses = {k: (v or {}).get("status") for k, v in mods.items()}
        expect(all(s in STATUSES for s in statuses.values()), f"statuses {statuses}")
        expect("ok" in statuses.values(), f"no module scored: {statuses}")
        expect(body.get("disclaimer"), "no disclaimer")
        return ", ".join(f"{k} {s}" for k, s in statuses.items())

    def batch(self) -> str:
        template = self.client.get(f"{API}/templates/combined.csv")
        expect_status(template, 200, "combined template")
        content = template.body
        if self.batch_rows:
            header, row = template.text().splitlines()[:2]
            content = ("\n".join([header] + [row] * self.batch_rows) + "\n").encode("utf-8")
        up = self.client.post_file(f"{API}/batch/combined?explain=none", "smoke.csv", content)
        expect_status(up, 202, "batch upload")
        job_id = up.json()["job_id"]
        end = time.monotonic() + self.job_timeout
        job: dict[str, Any] = {}
        while time.monotonic() < end:
            job = self.client.get(f"{API}/batch/jobs/{job_id}").json()
            if job.get("status") in ("done", "failed"):
                break
            time.sleep(1.0)
        expect(job.get("status") == "done", f"job {job.get('status')}: {job.get('failure_reason')}")
        res = self.client.get(f"{API}/batch/jobs/{job_id}/results?format=csv")
        expect_status(res, 200, "results CSV")
        rows = list(csv.DictReader(io.StringIO(res.text())))
        expect(len(rows) == job["rows_total"] > 0, f"{len(rows)} rows vs {job['rows_total']}")
        has_notice = bool(rows) and "notice" in rows[0]
        if self.expect_demo_notice:
            expect(has_notice, "results CSV has no public-demo notice column")
        summary = self.client.get(f"{API}/batch/jobs/{job_id}/summary")
        expect_status(summary, 200, "job summary")
        notice = ", notice column" if has_notice else ""
        return f"job done, {len(rows)} row(s), counts {job['counts']}{notice}"

    def burst(self) -> str:
        for i in range(1, self.burst_max + 1):
            r = self.client.get(f"{API}/models")
            if r.status == 429:
                retry = r.headers.get("retry-after")
                expect(retry is not None and retry.isdigit(), f"429 without Retry-After: {retry}")
                return f"429 after {i} requests, Retry-After {retry} s"
            expect_status(r, 200, f"burst request {i}")
        raise CheckError(f"no 429 within {self.burst_max} requests (rate limiting off?)")

    # ------------------------------------------------------------------ runner
    def run(self, name: str, fn: Callable[[], str]) -> bool:
        t0 = time.perf_counter()
        try:
            detail, ok = fn(), True
        except CheckError as e:
            detail, ok = str(e), False
        except (OSError, ValueError, KeyError, TypeError) as e:  # network, JSON, shape
            detail, ok = f"{type(e).__name__}: {e}", False
        detail = f"{detail} ({time.perf_counter() - t0:.2f} s)"
        self.results.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
        return ok


def origin_of(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def wait_ready(client: Client, seconds: float) -> float | None:
    """Poll /ready until it answers 200 (or the time is up); returns the seconds waited."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        try:
            if client.get(f"{API}/ready").status == 200:
                return time.monotonic() - t0
        except OSError:  # not listening yet
            pass
        time.sleep(1.0)
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("base_url", help="deployment root, e.g. https://<space>.hf.space")
    ap.add_argument("--timeout", type=float, default=30.0, help="per-request timeout (s)")
    ap.add_argument("--wait-ready", type=float, default=0.0, help="poll /ready up to N s first")
    ap.add_argument("--job-timeout", type=float, default=300.0)
    ap.add_argument("--burst-max", type=int, default=400)
    ap.add_argument("--skip-burst", action="store_true", help="do not test rate limiting")
    ap.add_argument(
        "--frontend-url", default=None, help="the frontend's own origin (API on another host)"
    )
    ap.add_argument("--api-only", action="store_true", help="skip the frontend checks")
    ap.add_argument(
        "--batch-rows", type=int, default=0, help="batch job size (repeats the template row)"
    )
    ap.add_argument(
        "--expect-demo-notice",
        action="store_true",
        help="require the PUBLIC_DEMO notice column in batch downloads",
    )
    args = ap.parse_args(argv)

    base = args.base_url.rstrip("/")
    expect_scheme = base.startswith(("http://", "https://"))
    if not expect_scheme:
        ap.error("base_url must start with http:// or https://")
    client = Client(base, args.timeout)
    if args.wait_ready:
        waited = wait_ready(client, args.wait_ready)
        if waited is None:
            print(f"FAIL ready-wait: /ready not 200 within {args.wait_ready:.0f} s")
            return 1
        print(f"INFO ready after {waited:.1f} s of polling", flush=True)

    front = Client(args.frontend_url.rstrip("/"), args.timeout) if args.frontend_url else None
    smoke = Smoke(
        client,
        args.expect_demo_notice,
        args.job_timeout,
        args.burst_max,
        frontend_client=front,
        batch_rows=args.batch_rows,
    )
    checks: list[tuple[str, Callable[[], str]]] = [
        ("health", smoke.health),
        ("ready", smoke.ready),
        ("models", smoke.models),
    ]
    if not args.api_only:
        checks.append(("frontend", smoke.frontend))
    if front is not None:
        checks.append(("cors", smoke.cors))
    checks += [
        ("security-headers", smoke.headers),
        ("combined-prediction", smoke.combined),
        ("batch-job", smoke.batch),
    ]
    if not args.skip_burst:
        checks.append(("rate-limit", smoke.burst))  # last: it spends this client's budget
    for name, fn in checks:
        smoke.run(name, fn)
    failed = [n for n, ok, _ in smoke.results if not ok]
    print(f"{len(smoke.results) - len(failed)}/{len(smoke.results)} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
