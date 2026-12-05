"""Module C presentation tiers: assignment, validation summary, metadata, report."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from modules.hospital_outcome.training.tiers import (
    assign_tiers,
    load_tier_config,
    tier_key,
    tier_summary,
)


def test_tier_config_is_presentation_only_and_dated() -> None:
    cfg = load_tier_config()
    assert cfg["names"] == {"lower": "Lower risk", "elevated": "Elevated risk", "high": "High risk"}
    assert "2026-12-05" in cfg["decided"] and "before any test evaluation" in cfg["decided"]


def test_assignment_boundaries() -> None:
    p = np.array([0.0, 0.0999, 0.1, 0.2499, 0.25, 0.9])
    assert list(assign_tiers(p, 0.1, 0.25)) == [
        "lower",
        "lower",
        "elevated",
        "elevated",
        "high",
        "high",
    ]
    assert [tier_key(float(x), 0.1, 0.25) for x in p] == list(assign_tiers(p, 0.1, 0.25))
    with pytest.raises(ValueError):
        assign_tiers(p, 0.3, 0.2)


def test_summary_adds_up_and_matches_operating_points() -> None:
    rng = np.random.default_rng(0)
    p = rng.random(2000)
    y = (rng.random(2000) < p * 0.4).astype(int)
    names = load_tier_config()["names"]
    s = {t["tier"]: t for t in tier_summary(y, p, 0.3, 0.8, names)}
    assert sum(t["n"] for t in s.values()) == len(p)
    assert sum(t["positives"] for t in s.values()) == y.sum()
    assert s["high"]["ppv_at_or_above"] == pytest.approx(y[p >= 0.8].mean())
    assert s["elevated"]["ppv_at_or_above"] == pytest.approx(y[p >= 0.3].mean())
    assert s["elevated"]["observed_rate"] == pytest.approx(y[(p >= 0.3) & (p < 0.8)].mean())
    assert s["lower"]["ppv_at_or_above"] == pytest.approx(y.mean())


def test_training_writes_tiers_from_its_own_thresholds(trained: Any) -> None:
    from modules.hospital_outcome.training.report import build_report

    _, cfg, r = trained
    t = r.metadata["risk_tiers"]
    ops = r.metadata["operating_points"]
    assert t["presentation_only"] is True
    assert t["bounds"] == {
        "primary": ops["primary"]["threshold"],
        "capacity": ops["capacity"]["threshold"],
    }
    high = next(x for x in t["validation"] if x["tier"] == "high")
    assert high["share"] == pytest.approx(ops["capacity"]["validation"]["flagged_share"])
    assert high["observed_rate"] == pytest.approx(ops["capacity"]["validation"]["ppv"])
    lower = next(x for x in t["validation"] if x["tier"] == "lower")
    prim = ops["primary"]["validation"]
    assert lower["share"] == pytest.approx(1 - prim["flagged_share"])
    text = build_report(r, cfg)
    assert "Risk tiers (presentation only)" in text and "High risk" in text
