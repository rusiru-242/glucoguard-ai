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
    "not_provided",
    "text",
    "details",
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
    details = block["details"]
    singles = {i["feature"] for i in up + down if i["kind"] == "feature"}
    assert {d["feature"] for d in details} >= singles
    # raw contributions add up to the model output
    raw = block["base_value"] + sum(d["contribution"] for d in details)
    assert abs(raw - block["model_output"]) < 1e-4
    # nothing not provided reaches the patient-facing lists or text
    missing = {d["feature"] for d in details if d["not_provided"]}
    shown = singles | {m["feature"] for i in up + down for m in i["members"]}
    assert not missing & shown
    for d in details:
        if d["not_provided"]:
            assert d["name"] in block["not_provided"]["features"]
    np_sum = sum(d["contribution"] for d in details if d["not_provided"])
    assert abs(block["not_provided"]["contribution"] - np_sum) < 1e-5
    # UI-safe fields: direction + share; shares over all display items add up to 100
    for i in up + down:
        assert 0 < i["share"] <= 100
    for st in wf["steps"]:
        assert st["direction"] in {"higher", "lower", "none"} and 0 <= st["share"] <= 100
    if any(abs(st["contribution"]) > 1e-9 for st in wf["steps"]):
        assert abs(sum(st["share"] for st in wf["steps"]) - 100) < 0.6  # rounding to 0.1
    np_block = block["not_provided"]
    assert set(np_block) == {"features", "direction", "share", "contribution"}
    # grouped display items add up to the ungrouped provided contributions
    provided = [d for d in details if not d["not_provided"]]
    wf_sum = sum(st["contribution"] for st in wf["steps"])
    assert abs(wf_sum - sum(d["contribution"] for d in details)) < 1e-4
    for i in up + down:
        if i["kind"] == "group":
            parts = [d["contribution"] for d in provided if d["group"] == i["feature"]]
            assert len(parts) == len(i["members"]) >= 1
            assert abs(i["contribution"] - sum(parts)) < 1e-5
            assert all(m["value_display"] in i["phrase"] for m in i["members"])
        else:
            assert i["members"] == [] and not any(
                d["group"] for d in provided if d["feature"] == i["feature"]
            )
    if probability is not None:
        assert abs(block["probability"] - probability) < 1e-4


__all__ = ["BLOCK_KEYS", "check_block"]
