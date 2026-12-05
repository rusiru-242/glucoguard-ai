"""Fake HTTP session/response objects for network-free downloader tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any


class FakeResponse:
    def __init__(self, status_code: int = 200, body: bytes = b"", chunk: int = 4):
        self.status_code = status_code
        self.headers: dict[str, str] = {}
        self._body = body
        self._chunk = chunk
        self.closed = False

    @property
    def text(self) -> str:
        return self._body.decode("utf-8")

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:
        step = min(chunk_size, self._chunk)
        for i in range(0, len(self._body), step):
            yield self._body[i : i + step]

    def close(self) -> None:
        self.closed = True


Handler = FakeResponse | Exception | Callable[[], FakeResponse]


class FakeSession:
    """Serves queued responses per URL; an Exception in the queue is raised instead."""

    def __init__(self, routes: dict[str, list[Handler]] | None = None):
        self.routes: dict[str, list[Handler]] = routes or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def add(self, url: str, *handlers: Handler) -> FakeSession:
        self.routes.setdefault(url, []).extend(handlers)
        return self

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append((url, kwargs))
        queue = self.routes.get(url)
        if not queue:
            return FakeResponse(404, b"<html>not found</html>")
        handler = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(handler, Exception):
            raise handler
        return handler() if callable(handler) else handler

    def urls(self) -> list[str]:
        return [u for u, _ in self.calls]
