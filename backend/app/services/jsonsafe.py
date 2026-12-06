"""JSON output for predictor results.

Predictor dicts can hold numpy scalars (e.g. ``numpy.bool_`` in an explanation block). They are
written as the equivalent Python value; no value is rounded or changed.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
from fastapi.responses import JSONResponse


def default(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=default, ensure_ascii=False, allow_nan=False)


def plain(obj: Any) -> Any:
    """``obj`` as plain JSON types (what a client receives)."""
    return json.loads(dumps(obj))


def is_nan(v: Any) -> bool:
    return isinstance(v, float) and math.isnan(v)


class PredictionResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return dumps(content).encode("utf-8")


__all__ = ["PredictionResponse", "default", "dumps", "is_nan", "plain"]
