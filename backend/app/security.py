"""Security middleware: response headers and per-client rate limiting (pure ASGI).

Both are transport concerns only; they never look at request bodies or change a response body
except to answer 429.

Rate limiting uses in-memory token buckets keyed by client: the socket peer address, or the
first ``X-Forwarded-For`` entry when ``TRUST_PROXY_HEADERS=true`` (only behind a proxy that sets
it). Buckets are per process: with several API processes the effective limit is multiplied, so
a shared deployment should also limit at the gateway (documentation/security.md).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.config import API_PREFIX
from backend.app.errors import log as error_log
from backend.app.errors import problem

# The API answers JSON / files only: nothing may be framed, scripted or embedded.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# Swagger UI / ReDoc pages load their bundles from jsDelivr and run an inline bootstrap script.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://fastapi.tiangolo.com "
    "https://cdn.redoc.ly; worker-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'none'"
)
DOCS_PATHS = (f"{API_PREFIX}/docs", f"{API_PREFIX}/redoc")
STATIC_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
]
HSTS = (b"strict-transport-security", b"max-age=31536000; includeSubDomains")


class SecurityHeadersMiddleware:
    """Adds security headers to every response; ``Cache-Control: no-store`` unless set.

    An exception that escapes the app before the response starts is answered here with the
    same generic 500 problem as the app's handler, so error responses carry the headers too
    (Starlette's own error middleware sits outside this one).
    """

    def __init__(self, app: ASGIApp, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        csp = DOCS_CSP if path.startswith(DOCS_PATHS) else API_CSP

        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = message.setdefault("headers", [])
                present = {k.lower() for k, _ in headers}
                extra = [*STATIC_HEADERS, (b"content-security-policy", csp.encode())]
                if self.hsts:
                    extra.append(HSTS)
                if b"cache-control" not in present:
                    extra.append((b"cache-control", b"no-store"))
                headers.extend((k, v) for k, v in extra if k not in present)
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception as exc:
            if started:
                raise
            error_log.error("unhandled error", extra={"fields": {"error_type": type(exc).__name__}})
            response = problem(500, "Internal server error", "An unexpected error occurred.")
            await response(scope, receive, send_with_headers)


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBuckets:
    """``capacity`` requests of burst, refilled at ``per_minute / 60`` per second, per key."""

    def __init__(self, per_minute: int, max_keys: int = 10_000) -> None:
        self.capacity = float(max(per_minute, 1))
        self.rate = self.capacity / 60.0
        self.max_keys = max_keys
        self._buckets: dict[str, _Bucket] = {}

    def take(self, key: str, now: float | None = None) -> float:
        """Spend one token; return 0 if allowed, else the seconds until one is available."""
        now = time.monotonic() if now is None else now
        b = self._buckets.get(key)
        if b is None:
            if len(self._buckets) >= self.max_keys:
                self._evict(now)
            b = self._buckets[key] = _Bucket(self.capacity, now)
        b.tokens = min(self.capacity, b.tokens + (now - b.updated) * self.rate)
        b.updated = now
        if b.tokens >= 1.0:
            b.tokens -= 1.0
            return 0.0
        return (1.0 - b.tokens) / self.rate

    def _evict(self, now: float) -> None:
        full_after = self.capacity / self.rate  # an idle bucket is full again after this
        stale = [k for k, b in self._buckets.items() if now - b.updated >= full_after]
        for k in stale or list(self._buckets)[: len(self._buckets) // 2]:
            del self._buckets[k]


EXEMPT = (f"{API_PREFIX}/health", f"{API_PREFIX}/ready", *DOCS_PATHS, f"{API_PREFIX}/openapi.json")


class RateLimitMiddleware:
    """429 + ``Retry-After`` when a client exceeds its bucket; uploads have their own bucket."""

    def __init__(
        self,
        app: ASGIApp,
        per_minute: int,
        batch_per_minute: int,
        trust_proxy_headers: bool = False,
    ) -> None:
        self.app = app
        self.default = TokenBuckets(per_minute)
        self.batch = TokenBuckets(batch_per_minute)
        self.trust_proxy_headers = trust_proxy_headers

    def client_key(self, scope: Scope) -> str:
        if self.trust_proxy_headers:
            for k, v in scope.get("headers") or []:
                if k.lower() == b"x-forwarded-for":
                    first = v.decode("latin-1").split(",")[0].strip()
                    if first:
                        return first
        client = scope.get("client")
        return client[0] if client else "unknown"

    def bucket_for(self, scope: Scope) -> TokenBuckets | None:
        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET")
        if method == "OPTIONS" or not path.startswith(API_PREFIX) or path.startswith(EXEMPT):
            return None
        is_upload = (
            method == "POST"
            and path.startswith(f"{API_PREFIX}/batch/")
            and not path.startswith(f"{API_PREFIX}/batch/jobs")
        )
        return self.batch if is_upload else self.default

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        bucket = self.bucket_for(scope) if scope["type"] == "http" else None
        if bucket is not None:
            wait = bucket.take(self.client_key(scope))
            if wait > 0:
                retry = max(1, math.ceil(wait))
                response = problem(
                    429,
                    "Too many requests",
                    f"Rate limit exceeded; retry after {retry} s.",
                    "rate-limited",
                    headers={"Retry-After": str(retry)},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


__all__ = [
    "API_CSP",
    "DOCS_CSP",
    "RateLimitMiddleware",
    "SecurityHeadersMiddleware",
    "TokenBuckets",
]
