"""Persistence hooks for predictions (filled in by the persistence layer)."""

from __future__ import annotations

from typing import Any

from fastapi import Request


def record_individual(
    request: Request, module: str, output: dict[str, Any], inputs: dict[str, Any]
) -> None:
    """Store an individual prediction (no-op until persistence is configured)."""
    store = getattr(request.app.state, "records", None)
    if store is not None:
        store.save_individual(request, module, output, inputs)


__all__ = ["record_individual"]


def record_combined(request: Request, output: dict[str, Any], inputs: dict[str, Any]) -> None:
    """Store each module result of a combined report (no-op until persistence is configured)."""
    store = getattr(request.app.state, "records", None)
    if store is not None:
        store.save_combined(request, output, inputs)


__all__ += ["record_combined"]
