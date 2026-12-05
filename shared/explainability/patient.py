"""Patient-level explanation block: top features up / down, plain-language text, waterfall data.

The block is JSON-safe and documented in documentation/api/explanation_schema.md. No image is
made per patient; the UI draws the waterfall from ``waterfall``.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from shared.explainability.display import FeatureDisplay, json_value
from shared.explainability.explainer import Explanation
from shared.explainability.text import ENDING, format_explanation

SCHEMA_VERSION = "1.0"
WATERFALL_TOP = 10
CALIBRATION_NOTE = (
    "Contributions explain the model before calibration ({space}); calibration is monotonic, "
    "so the order and direction of contributions also hold for the calibrated probability."
)


def _item(feature: str, value: Any, shap_value: float, display: FeatureDisplay) -> dict[str, Any]:
    return {
        "feature": feature,
        "name": display.name(feature),
        "value": json_value(value),
        "value_display": display.value_text(feature, value),
        "unit": display.unit(feature) or None,
        "phrase": display.phrase(feature, value),
        "direction": "higher" if shap_value > 0 else "lower",
        "contribution": round(float(shap_value), 6),
    }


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
    """Explanation block for row ``i`` of ``expl``."""
    shap_row = expl.shap_values[i]
    x = expl.X.iloc[i]
    items = [
        _item(f, x[f], float(v), display) for f, v in zip(expl.features, shap_row, strict=True)
    ]
    order = np.argsort(-np.abs(shap_row), kind="stable")
    up = sorted((it for it in items if it["contribution"] > 0), key=lambda d: -d["contribution"])
    down = sorted((it for it in items if it["contribution"] < 0), key=lambda d: d["contribution"])
    top_up, top_down = up[:top_k], down[:top_k]

    shown = [items[j] for j in order[:WATERFALL_TOP]]
    rest = [items[j] for j in order[WATERFALL_TOP:]]
    steps = [
        {k: it[k] for k in ("feature", "name", "value_display", "contribution")} for it in shown
    ]
    if rest:
        steps.append(
            {
                "feature": None,
                "name": f"{len(rest)} other features",
                "value_display": None,
                "contribution": round(float(sum(it["contribution"] for it in rest)), 6),
            }
        )
    output = float(expl.output[i])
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
        "text": format_explanation(top_up, top_down, display.outcome(label)),
        "waterfall": {
            "base_value": round(expl.base_value, 6),
            "steps": steps,
            "model_output": round(output, 6),
            "output_space": expl.output_space,
        },
        "notes": [
            CALIBRATION_NOTE.format(space=expl.output_space.replace("_", "-")),
            ENDING,
        ],
    }


def compact_top(block: dict[str, Any], key: str) -> str:
    """``"BMI (34.2 kg/m²) +0.41; Age (64 years) +0.22"`` for batch columns."""
    return "; ".join(
        f"{it['name']} ({it['value_display']}) {it['contribution']:+.3f}" for it in block[key]
    )


__all__ = ["SCHEMA_VERSION", "compact_top", "patient_explanation"]
