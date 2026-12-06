"""Request-ID and access-log middleware (pure ASGI, so it does not buffer responses)."""

from __future__ import annotations

import re
import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.log import get_api_logger, log_event, request_id_var

HEADER = "x-request-id"
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
log = get_api_logger("access")


class RequestIdMiddleware:
    """Accepts a safe ``X-Request-ID`` from the client or makes one; echoes it in the response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        given = headers.get(HEADER.encode(), b"").decode("latin-1")
        rid = given if _SAFE_ID.match(given) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        scope.setdefault("state", {})["request_id"] = rid
        start = time.perf_counter()
        status: dict[str, Any] = {"code": 500}

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                message.setdefault("headers", []).append((HEADER.encode(), rid.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            log_event(
                log,
                "request",
                request_id=rid,
                method=scope.get("method"),
                path=scope.get("path"),  # path only: no query string
                status=status["code"],
                duration_ms=round(1000 * (time.perf_counter() - start), 1),
            )
            request_id_var.reset(token)


__all__ = ["HEADER", "RequestIdMiddleware"]
