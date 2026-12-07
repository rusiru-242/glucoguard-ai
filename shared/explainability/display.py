"""Friendly names, units and value phrases from configs/feature_display.yaml.

The same file is read by the explanation formatter, the API and the UI, so a feature is named
the same way everywhere.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from shared.utilities.paths import get_project_root

KINDS = {"numeric", "binary", "categorical"}
MISSING_CATEGORY = "Missing"  # imputer fill value for categorical features
SINGULAR = {
    "years": "year",
    "days": "day",
    "visits": "visit",
    "admissions": "admission",
    "tests": "test",
    "procedures": "procedure",
    "medications": "medication",
    "diagnoses": "diagnosis",
    "drinks/day": "drink/day",
}


def is_missing(value: Any) -> bool:
    if value is None or value is pd.NA:
        return True
    return isinstance(value, float) and math.isnan(value)


def lower_first(text: str) -> str:
    """Lower-case the first letter unless the word is an acronym (BMI, HDL, HbA1c)."""
    first = text.split(" ", 1)[0]
    if any(c.isupper() for c in first[1:]):
        return text
    return text[:1].lower() + text[1:]


def json_value(value: Any) -> Any:
    """JSON-safe value: numpy scalars -> Python, NaN / NA -> None."""
    if hasattr(value, "item") and not isinstance(value, str):
        value = value.item()
    return None if is_missing(value) else value


class FeatureDisplay:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.features: dict[str, dict[str, Any]] = dict(cfg["features"])
        self.missing_default = str(cfg.get("missing_default", "{name} not provided"))
        self.outcomes: dict[str, str] = dict(cfg.get("outcomes") or {})
        self.missing_note_min_share = float(cfg.get("missing_note_min_share", 0.05))
        for name, e in self.features.items():
            if e.get("kind") not in KINDS or not e.get("name"):
                raise ValueError(f"feature_display: {name} needs a name and a kind in {KINDS}")
        self.groups: dict[str, dict[str, Any]] = dict(cfg.get("groups") or {})
        self.group_of: dict[str, str] = {}
        for key, g in self.groups.items():
            if not g.get("name") or not g.get("members"):
                raise ValueError(f"feature_display: group {key} needs a name and members")
            for f in g["members"]:
                if f not in self.features:
                    raise ValueError(f"feature_display: group {key} member {f} is not a feature")
                if f in self.group_of:
                    raise ValueError(
                        f"feature_display: {f} is in groups {self.group_of[f]} and {key}"
                    )
                self.group_of[f] = key
            unknown = set(g.get("labels") or {}) - set(g["members"])
            if unknown:
                raise ValueError(f"feature_display: group {key} labels non-members {unknown}")

    @classmethod
    def load(cls, path: Path | None = None) -> FeatureDisplay:
        return _load(str(path or get_project_root() / "configs" / "feature_display.yaml"))

    def outcome(self, label: str) -> str:
        return self.outcomes.get(label, "")

    def not_provided(self, feature: str, value: Any) -> bool:
        """True when the value was not provided: None / NaN, or the category "Missing"."""
        if is_missing(value):
            return True
        return self.entry(feature)["kind"] == "categorical" and value == MISSING_CATEGORY

    def member_text(self, feature: str, value: Any) -> str:
        """A group member as shown in the group's phrase, e.g. "systolic 142 mmHg"."""
        group = self.groups[self.group_of[feature]]
        labels = group.get("labels") or {}
        label = labels.get(feature)
        if label == "":  # an empty label shows the value alone, e.g. "52 years"
            return self.value_text(feature, value)
        name = str(label) if label else lower_first(self.name(feature))
        sep = " " if self.entry(feature)["kind"] == "numeric" else ": "
        return f"{name}{sep}{self.value_text(feature, value)}"

    def entry(self, feature: str) -> dict[str, Any]:
        if feature not in self.features:
            raise KeyError(f"{feature} is not in configs/feature_display.yaml")
        return self.features[feature]

    def name(self, feature: str) -> str:
        return str(self.entry(feature)["name"])

    def unit(self, feature: str) -> str:
        return str(self.entry(feature).get("unit") or "")

    def _category(self, e: dict[str, Any], value: Any) -> Any:
        values = e.get("values") or {}
        if value in values:
            return value
        if isinstance(value, float) and value.is_integer() and int(value) in values:
            return int(value)
        return value

    def value_text(self, feature: str, value: Any) -> str:
        """The value as shown in tables: number with unit, yes / no, or the category."""
        e = self.entry(feature)
        if is_missing(value):
            return "not provided"
        if e["kind"] == "numeric":
            d = int(e.get("decimals", 1))
            unit = self.unit(feature)
            num = f"{float(value):,.{d}f}"
            if num == "1":
                unit = SINGULAR.get(unit, unit)
            return f"{num} {unit}".strip() if unit != "%" else f"{num}%"
        if e["kind"] == "binary":
            return "yes" if float(value) >= 0.5 else "no"
        label = (e.get("values") or {}).get(self._category(e, value))
        return str(label) if label is not None else str(value)

    def phrase(self, feature: str, value: Any) -> str:
        """A readable phrase for the feature at this value (e.g. "BMI of 34.2 kg/m²")."""
        e = self.entry(feature)
        if is_missing(value):
            name = lower_first(str(e["name"]))
            return str(e.get("missing") or self.missing_default.format(name=name))
        if e["kind"] == "numeric":
            return str(e["phrase"]).format(value=self.value_text(feature, value))
        if e["kind"] == "binary":
            values = e["values"]
            return str(values[1] if float(value) >= 0.5 else values[0])
        key = self._category(e, value)
        label = (e.get("values") or {}).get(key)
        prefix = str(e.get("prefix") or "")
        if label is None:
            return f"{prefix}{value}" if prefix else f'{lower_first(str(e["name"]))} "{value}"'
        return f"{prefix}{label}"


@lru_cache(maxsize=4)
def _load(path: str) -> FeatureDisplay:
    return FeatureDisplay(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


__all__ = ["MISSING_CATEGORY", "FeatureDisplay", "is_missing", "json_value"]
