"""Plain-language text for one patient-level explanation.

Rules (tested):

- features are "associated with a higher / lower estimated risk"; never "causes" or "because";
- no advice: nothing addressed to the reader ("you should", ...);
- values are given as readable phrases ("a BMI of 34.2 kg/m²") from configs/feature_display.yaml;
- every text ends with :data:`ENDING`.
"""

from __future__ import annotations

import re
from typing import Any

ENDING = (
    "This explains the model's estimate, not the cause of any condition. "
    "Research prototype — not for clinical diagnosis."
)
MISSING_NOTE = "Some values were not provided, so this estimate is less certain."
BANNED = ("causes", "because", "you should", "diagnosis of")
_BANNED_RE = re.compile("|".join(re.escape(b) for b in BANNED), re.IGNORECASE)


class BannedWordError(ValueError):
    """The generated text contains a banned word or phrase."""


def _join(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def check_text(text: str) -> str:
    found = _BANNED_RE.findall(text)
    if found:
        raise BannedWordError(f"explanation text contains banned wording: {sorted(set(found))}")
    return text


def format_explanation(
    increasing: list[dict[str, Any]],
    decreasing: list[dict[str, Any]],
    outcome: str = "",
    missing_note: bool = False,
) -> str:
    """Text from the top increasing / decreasing items (each with a ``phrase``).

    ``outcome`` names what is estimated, e.g. "of an HbA1c of 5.7% or higher"; it follows
    "a higher estimated risk". ``missing_note`` adds :data:`MISSING_NOTE` before the ending.
    """
    target = f"a higher estimated risk {outcome}".strip()
    up = [str(i["phrase"]) for i in increasing]
    down = [str(i["phrase"]) for i in decreasing]
    sentences = []
    if up:
        sentences.append(
            f"Compared with the average profile in the model's training data, {_join(up)} "
            f"{'was' if len(up) == 1 else 'were'} most associated with {target}."
        )
    else:
        sentences.append(f"No feature was associated with {target}.")
    if down:
        sentences.append(
            f"{_join(down)[:1].upper()}{_join(down)[1:]} "
            f"{'was' if len(down) == 1 else 'were'} most associated with a lower estimated risk."
        )
    else:
        sentences.append("No feature was associated with a lower estimated risk.")
    if missing_note:
        sentences.append(MISSING_NOTE)
    sentences.append(ENDING)
    return check_text(" ".join(sentences))


__all__ = [
    "BANNED",
    "ENDING",
    "MISSING_NOTE",
    "BannedWordError",
    "check_text",
    "format_explanation",
]
