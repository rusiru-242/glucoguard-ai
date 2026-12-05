"""Diagnosis inputs -> the ICD-9 clinical groups the model was trained on.

Three ways to give a diagnosis (one per diagnosis slot):

1. ``diag_N``        an ICD-9 code (e.g. ``"428.0"``, ``"250.83"``, ``"V57"``): mapped with the
                     exact Phase 03 grouping (Strack et al. 2014; configs/module_c.yaml).
2. ``diag_N_group``  the group directly (``circulatory``, ``diabetes``, ...).
3. ``diag_N_icd10``  an ICD-10(-CM) code (e.g. ``"I50.9"``, ``"E11.65"``): mapped at CHAPTER /
                     block level with ``ICD10_BLOCKS`` below.

The ICD-10 mapping is an APPROXIMATION written for this prototype, not an official crosswalk
(GEMs). It assigns whole chapters / blocks to the closest training group; codes whose ICD-9
counterpart would fall elsewhere are misgrouped. The model was trained on ICD-9 data only.
"""

from __future__ import annotations

import re
from typing import Any

from modules.hospital_outcome.preprocessing.build import icd9_group

GROUPS = [
    "circulatory",
    "respiratory",
    "digestive",
    "diabetes",
    "injury",
    "musculoskeletal",
    "genitourinary",
    "neoplasms",
    "other",
]

# (first code, last code, group) on letter + two-digit category; first match wins.
# R-codes follow the ICD-9 symptom codes the grouping includes: 785 (cardiovascular symptoms)
# -> circulatory, 786 (respiratory / chest) -> respiratory, 787 (digestive) -> digestive,
# 788 (urinary) -> genitourinary.
ICD10_BLOCKS: list[tuple[str, str, str]] = [
    ("E08", "E13", "diabetes"),
    ("I00", "I99", "circulatory"),
    ("R00", "R03", "circulatory"),
    ("J00", "J99", "respiratory"),
    ("R04", "R09", "respiratory"),
    ("K00", "K95", "digestive"),
    ("R10", "R19", "digestive"),
    ("S00", "T88", "injury"),
    ("M00", "M99", "musculoskeletal"),
    ("N00", "N99", "genitourinary"),
    ("R30", "R39", "genitourinary"),
    ("C00", "D49", "neoplasms"),
]
ICD10_NOTE = (
    "ICD-10 diagnosis mapped to a training group at chapter/block level (approximation; the "
    "model was trained on ICD-9 codes)"
)
_ICD10 = re.compile(r"^([A-Z])(\d{2})")
# 1-3 digits: the UCI data drop leading zeros ("8" = 008).
_ICD9 = re.compile(r"^(\d{1,3}(\.\d{1,2})?|V\d{2}(\.\d{1,2})?|E\d{3}(\.\d)?)$")


class DiagnosisError(ValueError):
    """An unreadable diagnosis code."""


def _key(letter: str, num: int) -> tuple[str, int]:
    return letter, num


def icd10_group(code: str) -> str:
    s = code.strip().upper().replace(" ", "")
    m = _ICD10.match(s)
    if not m:
        raise DiagnosisError(f"not an ICD-10 code: {code!r} (expected e.g. 'I50.9')")
    k = _key(m.group(1), int(m.group(2)))
    for lo, hi, group in ICD10_BLOCKS:
        if _key(lo[0], int(lo[1:])) <= k <= _key(hi[0], int(hi[1:])):
            return group
    return "other"


def icd9_to_group(code: str, groups: dict[str, Any], other: str) -> str:
    s = code.strip().upper()
    if not _ICD9.match(s):
        raise DiagnosisError(
            f"not an ICD-9 code: {code!r} (expected e.g. '428', '250.83', 'V57', 'E888')"
        )
    g = icd9_group(s, groups, other)
    return g if g is not None else other


def diagnosis_group(
    icd9: str | None,
    icd10: str | None,
    group: str | None,
    groups: dict[str, Any],
    other: str,
) -> tuple[str | None, list[str]]:
    """``(group or None, notes)`` from whichever single input is given."""
    if group is not None:
        if group not in GROUPS:
            raise DiagnosisError(f"diagnosis group must be one of {GROUPS}, got {group!r}")
        return group, []
    if icd9 is not None:
        return icd9_to_group(icd9, groups, other), []
    if icd10 is not None:
        return icd10_group(icd10), [ICD10_NOTE]
    return None, []


__all__ = [
    "GROUPS",
    "ICD10_BLOCKS",
    "ICD10_NOTE",
    "DiagnosisError",
    "diagnosis_group",
    "icd10_group",
    "icd9_to_group",
]
