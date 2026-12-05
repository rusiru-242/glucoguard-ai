"""Three presentation tiers for Module C (configs/module_c_risk_tiers.yaml).

The tiers reuse the two pre-registered thresholds and do not change the model:
``p < primary`` -> lower, ``primary <= p < capacity`` -> elevated, ``p >= capacity`` -> high.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from shared.utilities.config import load_config

TIER_CONFIG = "configs/module_c_risk_tiers.yaml"
TIER_KEYS = ("lower", "elevated", "high")
MARK_START = "<!-- risk-tiers:start -->"
MARK_END = "<!-- risk-tiers:end -->"


def load_tier_config(path: Path | str | None = None) -> dict[str, Any]:
    cfg = load_config(path if path is not None else Path(TIER_CONFIG).name)
    if set(cfg["names"]) != set(TIER_KEYS):
        raise ValueError(f"risk tier names must be {TIER_KEYS}, got {sorted(cfg['names'])}")
    return cfg


def _check(primary: float, capacity: float) -> None:
    if not primary < capacity:
        raise ValueError(f"primary threshold {primary} must be below capacity {capacity}")


def tier_key(p: float, primary: float, capacity: float) -> str:
    _check(primary, capacity)
    return "high" if p >= capacity else "elevated" if p >= primary else "lower"


def assign_tiers(p: np.ndarray, primary: float, capacity: float) -> np.ndarray:
    _check(primary, capacity)
    p = np.asarray(p, dtype=float)
    return np.where(p >= capacity, "high", np.where(p >= primary, "elevated", "lower"))


def tier_summary(
    y: np.ndarray, p: np.ndarray, primary: float, capacity: float, names: dict[str, str]
) -> list[dict[str, Any]]:
    """Per tier on VALIDATION: n, share, positives, observed readmission rate (= the PPV of
    flagging exactly that tier) and the PPV of flagging that tier or above."""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    keys = assign_tiers(p, primary, capacity)
    lower_bound = {"lower": None, "elevated": primary, "high": capacity}
    upper_bound = {"lower": primary, "elevated": capacity, "high": None}
    out = []
    for k in TIER_KEYS:
        m = keys == k
        lb = lower_bound[k]
        at_or_above = np.ones_like(m) if lb is None else p >= lb
        out.append(
            {
                "tier": k,
                "name": names[k],
                "from": lb,
                "below": upper_bound[k],
                "n": int(m.sum()),
                "share": float(m.mean()),
                "positives": int(y[m].sum()),
                "observed_rate": float(y[m].mean()) if m.any() else None,
                "ppv_at_or_above": float(y[at_or_above].mean()),
            }
        )
    return out


def tier_metadata(
    tier_cfg: dict[str, Any], y: np.ndarray, p: np.ndarray, ops: dict[str, Any]
) -> dict[str, Any]:
    primary = float(ops["primary"]["threshold"])
    capacity = float(ops["capacity"]["threshold"])
    return {
        "config": TIER_CONFIG,
        "decided": tier_cfg["decided"],
        "presentation_only": True,
        "names": dict(tier_cfg["names"]),
        "bounds": {"primary": primary, "capacity": capacity},
        "rule": "p < primary -> lower; primary <= p < capacity -> elevated; p >= capacity -> high",
        "validation": tier_summary(y, p, primary, capacity, tier_cfg["names"]),
        "prevalence_val": float(np.mean(y)),
    }


def tier_report_section(meta: dict[str, Any]) -> str:
    b = meta["bounds"]
    rows = []
    for t in meta["validation"]:
        lo = "–" if t["from"] is None else f"{t['from']:.4f}"
        hi = "–" if t["below"] is None else f"{t['below']:.4f}"
        rate = "–" if t["observed_rate"] is None else f"{t['observed_rate']:.3f}"
        rows.append(
            f"| {t['name']} | {lo} | {hi} | {t['n']:,} | {t['share']:.3f} | {t['positives']:,} "
            f"| {rate} | {t['ppv_at_or_above']:.3f} |"
        )
    return "\n".join(
        [
            MARK_START,
            "### Risk tiers (presentation only)",
            "",
            f"Decided {meta['decided']}. The model, calibration and both thresholds are "
            f"unchanged: below the primary threshold ({b['primary']:.4f}) → "
            f"\"{meta['names']['lower']}\"; from the primary up to the capacity threshold "
            f"({b['capacity']:.4f}) → \"{meta['names']['elevated']}\"; at or above the capacity "
            f"threshold (top 20% on validation) → \"{meta['names']['high']}\". "
            "`in_top_20_percent` is kept and equals the top tier.",
            "",
            "| Tier | From | Below | Validation n | Share | Readmitted | Observed rate (PPV of "
            "the tier) | PPV at this tier or above |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            *rows,
            "",
            f"Validation prevalence {meta['prevalence_val']:.3f}. Tier rates are validation "
            "estimates; the thresholds were chosen on the same data, so they are optimistic.",
            MARK_END,
        ]
    )


def update_report(report_path: Path, section: str, after: str) -> None:
    """Replace the marked tier section, or insert it after the line starting with ``after``."""
    text = report_path.read_text(encoding="utf-8")
    if MARK_START in text:
        a, b = text.index(MARK_START), text.index(MARK_END) + len(MARK_END)
        text = text[:a] + section + text[b:]
    else:
        i = text.index(after)
        j = text.index("\n", i) + 1
        text = text[:j] + "\n" + section + "\n" + text[j:]
    report_path.write_text(text, encoding="utf-8")


__all__ = [
    "TIER_CONFIG",
    "TIER_KEYS",
    "assign_tiers",
    "load_tier_config",
    "tier_key",
    "tier_metadata",
    "tier_report_section",
    "tier_summary",
    "update_report",
]
