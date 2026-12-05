"""Patient-level explanation block: top features up / down, plain-language text, waterfall data.

The block is JSON-safe and documented in documentation/api/explanation_schema.md. No image is
made per patient; the UI draws the waterfall from ``waterfall``.
"""

from __future__ import annotations

from typing import Any

from shared.explainability.display import FeatureDisplay, json_value, lower_first
from shared.explainability.explainer import Explanation
from shared.explainability.text import ENDING, MISSING_NOTE, format_explanation

SCHEMA_VERSION = "1.1"
WATERFALL_TOP = 10
NOT_PROVIDED_NAME = "Values not provided"
CALIBRATION_NOTE = (
    "Contributions explain the model before calibration ({space}); calibration is monotonic, "
    "so the order and direction of contributions also hold for the calibrated probability."
)


def _item(feature: str, value: Any, shap_value: float, display: FeatureDisplay) -> dict[str, Any]:
    return {
        "kind": "feature",
        "feature": feature,
        "name": display.name(feature),
        "value": json_value(value),
        "value_display": display.value_text(feature, value),
        "unit": display.unit(feature) or None,
        "phrase": display.phrase(feature, value),
        "direction": "higher" if shap_value > 0 else "lower",
        "share": 0.0,
        "contribution": round(float(shap_value), 6),
        "members": [],
    }


def _group_item(
    key: str, members: list[tuple[str, Any, float]], display: FeatureDisplay
) -> dict[str, Any]:
    """One display item for a group: summed contribution, phrase listing the member values."""
    total = float(sum(c for _, _, c in members))
    name = str(display.groups[key]["name"])
    shown = ", ".join(display.member_text(f, v) for f, v, _ in members)
    return {
        "kind": "group",
        "feature": key,
        "name": name,
        "value": None,
        "value_display": shown,
        "unit": None,
        "phrase": f"{lower_first(name)} ({shown})",
        "direction": "higher" if total > 0 else "lower",
        "share": 0.0,
        "contribution": round(total, 6),
        "members": [
            {
                "feature": f,
                "name": display.name(f),
                "value": json_value(v),
                "value_display": display.value_text(f, v),
            }
            for f, v, _ in members
        ],
    }


def display_items(
    details: list[dict[str, Any]], x: Any, display: FeatureDisplay
) -> list[dict[str, Any]]:
    """Patient-facing items: provided features, with each group's members summed into one item.

    The contributions of the items add up to the sum of the provided features' contributions.
    """
    items: list[dict[str, Any]] = []
    grouped: dict[str, list[tuple[str, Any, float]]] = {}
    for d in details:
        if d["not_provided"]:
            continue
        f = d["feature"]
        key = display.group_of.get(f)
        if key is None:
            items.append(_item(f, x[f], d["contribution"], display))
        else:
            grouped.setdefault(key, []).append((f, x[f], d["contribution"]))
    for key, members in grouped.items():
        order = display.groups[key]["members"]
        members.sort(key=lambda m: order.index(m[0]))
        items.append(_group_item(key, members, display))
    items.sort(key=lambda it: -abs(it["contribution"]))
    return items


def _detail(feature: str, value: Any, shap_value: float, display: FeatureDisplay) -> dict[str, Any]:
    """Raw per-feature contribution (research use; model units, not for patient display)."""
    return {
        "feature": feature,
        "name": display.name(feature),
        "value": json_value(value),
        "value_display": display.value_text(feature, value),
        "not_provided": display.not_provided(feature, value),
        "group": display.group_of.get(feature),
        "contribution": round(float(shap_value), 6),
    }


def _share(value: float, denominator: float) -> float:
    """``|value|`` as a percentage of ``denominator`` (one decimal)."""
    return round(100 * abs(value) / denominator, 1) if denominator > 0 else 0.0


def _not_provided(missing: list[dict[str, Any]], denominator: float) -> dict[str, Any]:
    net = float(sum(d["contribution"] for d in missing))
    abs_sum = float(sum(abs(d["contribution"]) for d in missing))
    return {
        "features": [d["name"] for d in missing],
        "direction": _direction(net),
        "share": _share(abs_sum, denominator),
        "contribution": round(net, 6),
    }


def _direction(value: float) -> str:
    return "higher" if value > 0 else "lower" if value < 0 else "none"


def _waterfall_steps(items: list[dict[str, Any]], missing: dict[str, Any]) -> list[dict[str, Any]]:
    order = sorted(items, key=lambda it: -abs(it["contribution"]))
    shown, rest = order[:WATERFALL_TOP], order[WATERFALL_TOP:]
    keys = ("feature", "name", "value_display", "direction", "share", "contribution")
    steps = [{k: it[k] for k in keys} for it in shown]
    if rest:
        net = float(sum(it["contribution"] for it in rest))
        steps.append(
            {
                "feature": None,
                "name": f"{len(rest)} other features",
                "value_display": None,
                "direction": _direction(net),
                "share": round(float(sum(it["share"] for it in rest)), 1),
                "contribution": round(net, 6),
            }
        )
    if missing["features"]:
        steps.append(
            {
                "feature": None,
                "name": NOT_PROVIDED_NAME,
                "value_display": None,
                "direction": missing["direction"],
                "share": missing["share"],
                "contribution": missing["contribution"],
            }
        )
    return steps


def patient_explanation(
    expl: Explanation,
    i: int,
    display: FeatureDisplay,
    model_id: str,
    model_version: str,
    label: str,
    top_k: int = 3,
    background_rows: int | None = None,
) -> dict[str, Any]:
    """Explanation block for row ``i`` of ``expl``.

    Features whose value was not provided are kept out of the top lists and the text; their
    contributions are summed in ``not_provided``. Correlated features in a display group
    (configs/feature_display.yaml ``groups``) are shown as one item. Every raw per-feature
    contribution is in ``details``.
    """
    shap_row = expl.shap_values[i]
    x = expl.X.iloc[i]
    details = [
        _detail(f, x[f], float(v), display) for f, v in zip(expl.features, shap_row, strict=True)
    ]
    details.sort(key=lambda d: -abs(d["contribution"]))
    missing_rows = [d for d in details if d["not_provided"]]
    items = display_items(details, x, display)
    # share = |contribution| as % of all display-level |contributions| (display items plus each
    # not-provided feature), so the shares of the items and of `not_provided` add up to 100
    denominator = float(
        sum(abs(it["contribution"]) for it in items)
        + sum(abs(d["contribution"]) for d in missing_rows)
    )
    for it in items:
        it["share"] = _share(it["contribution"], denominator)
    missing = _not_provided(missing_rows, denominator)

    up = sorted((it for it in items if it["contribution"] > 0), key=lambda d: -d["contribution"])
    down = sorted((it for it in items if it["contribution"] < 0), key=lambda d: d["contribution"])
    top_up, top_down = up[:top_k], down[:top_k]
    note = bool(missing_rows) and missing["share"] >= 100 * display.missing_note_min_share

    output = float(expl.output[i])
    notes = [CALIBRATION_NOTE.format(space=expl.output_space.replace("_", "-"))]
    if note:
        notes.append(MISSING_NOTE)
    notes.append(ENDING)
    return {
        "schema_version": SCHEMA_VERSION,
        "model_id": model_id,
        "model_version": model_version,
        "method": f"SHAP {expl.explainer}",
        "explained_output": expl.output_space,
        "background": {"source": "TRAIN", "rows": background_rows},
        "base_value": round(expl.base_value, 6),
        "model_output": round(output, 6),
        "probability": round(float(expl.probability[i]), 4),
        "top_increasing": top_up,
        "top_decreasing": top_down,
        "not_provided": missing,
        "text": format_explanation(top_up, top_down, display.outcome(label), missing_note=note),
        "waterfall": {
            "base_value": round(expl.base_value, 6),
            "steps": _waterfall_steps(items, missing),
            "model_output": round(output, 6),
            "output_space": expl.output_space,
        },
        "details": details,
        "notes": notes,
    }


def compact_top(block: dict[str, Any], key: str) -> str:
    """``"BMI (34.2 kg/m²) [higher, 31%]; Age (64 years) [higher, 18%]"`` for batch columns.

    Direction and share only: raw SHAP values are never shown to users.
    """
    return "; ".join(
        f"{it['name']} ({it['value_display']}) [{it['direction']}, {it['share']:.0f}%]"
        for it in block[key]
    )


__all__ = ["SCHEMA_VERSION", "compact_top", "display_items", "patient_explanation"]
