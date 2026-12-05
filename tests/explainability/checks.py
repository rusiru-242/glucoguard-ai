"""Shared assertions for explanation blocks (used by the module predictor tests)."""

from __future__ import annotations

from typing import Any

from shared.explainability.text import BANNED, ENDING

BLOCK_KEYS = {
    "schema_version",
    "model_id",
    "model_version",
    "method",
    "explained_output",
    "background",
    "base_value",
    "model_output",
    "probability",
    "top_increasing",
    "top_decreasing",
    "text",
    "waterfall",
    "notes",
}


def check_block(block: dict[str, Any], probability: float | None = None) -> None:
    assert set(block) == BLOCK_KEYS
    assert block["explained_output"] in {"log_odds", "probability"}
    assert block["background"]["source"] == "TRAIN"
    up, down = block["top_increasing"], block["top_decreasing"]
    assert len(up) <= 3 and len(down) <= 3
    assert all(i["contribution"] > 0 and i["direction"] == "higher" for i in up)
    assert all(i["contribution"] < 0 and i["direction"] == "lower" for i in down)
    assert [i["contribution"] for i in up] == sorted((i["contribution"] for i in up), reverse=True)
    assert [i["contribution"] for i in down] == sorted(i["contribution"] for i in down)
    for i in up + down:
        assert i["name"] and i["phrase"] and i["value_display"]
    text = block["text"]
    assert text.endswith(ENDING)
    assert not any(b in text.lower() for b in BANNED)
    wf = block["waterfall"]
    total = wf["base_value"] + sum(s["contribution"] for s in wf["steps"])
    assert abs(total - wf["model_output"]) < 1e-4  # waterfall adds up (rounded to 1e-6)
    if probability is not None:
        assert abs(block["probability"] - probability) < 1e-4


__all__ = ["BLOCK_KEYS", "check_block"]
