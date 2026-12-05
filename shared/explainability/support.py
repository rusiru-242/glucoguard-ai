"""Explanation support for the module predictors (``explain=True`` / ``explain="top3"``).

Explainers are built on first use from the model's saved TRAIN background
(``xai_background.json``), so predictors without explanations load exactly as before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from shared.explainability.background import load_background
from shared.explainability.display import FeatureDisplay
from shared.explainability.explainer import DEFAULT_N_JOBS, ModelExplainer
from shared.explainability.patient import compact_top, patient_explanation

BATCH_MODES = ("none", "top3")
TOP_K = 3


def check_batch_mode(explain: str) -> str:
    if explain not in BATCH_MODES:
        raise ValueError(f"explain must be one of {BATCH_MODES}, got {explain!r}")
    return explain


class ModelExplanations:
    """Lazily built explainer for one predictor model."""

    def __init__(
        self,
        model_id: str,
        model_dir: Path,
        model: Any,
        metadata: dict[str, Any],
        root: Path | None,
        n_jobs: int = DEFAULT_N_JOBS,
    ) -> None:
        self.model_id = model_id
        self.model_dir = model_dir
        self.model = model
        self.metadata = metadata
        self.root = root
        self.n_jobs = n_jobs
        self._explainer: ModelExplainer | None = None
        self._display: FeatureDisplay | None = None

    @property
    def features(self) -> list[str]:
        f = self.metadata["features"]
        return list(f["numeric"]) + list(f["categorical"])

    @property
    def explainer(self) -> ModelExplainer:
        if self._explainer is None:
            bg = load_background(self.model_dir, self.root)
            self._explainer = ModelExplainer(self.model, self.features, bg, n_jobs=self.n_jobs)
        return self._explainer

    @property
    def display(self) -> FeatureDisplay:
        if self._display is None:
            local = self.root / "configs" / "feature_display.yaml" if self.root else None
            self._display = FeatureDisplay.load(local if local and local.exists() else None)
        return self._display

    def blocks(self, X: pd.DataFrame) -> list[dict[str, Any]]:
        """One explanation block per row of ``X`` (the model's input features)."""
        if len(X) == 0:
            return []
        ex = self.explainer
        expl = ex.explain(X[self.features])
        return [
            patient_explanation(
                expl,
                i,
                self.display,
                self.model_id,
                str(self.metadata["version"]),
                str(self.metadata["label"]),
                TOP_K,
                ex.background_rows,
            )
            for i in range(len(expl))
        ]


def compact_columns(block: dict[str, Any] | None, prefix: str = "") -> dict[str, Any]:
    """Batch columns for ``explain="top3"`` (None for rows without an explanation)."""
    if block is None:
        return {f"{prefix}top_increasing": None, f"{prefix}top_decreasing": None}
    return {
        f"{prefix}top_increasing": compact_top(block, "top_increasing"),
        f"{prefix}top_decreasing": compact_top(block, "top_decreasing"),
    }


__all__ = ["BATCH_MODES", "ModelExplanations", "check_batch_mode", "compact_columns"]
