"""Response schemas for the model catalogue (documentation; values come from files)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ModelInfo(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: str = Field(examples=["module_b.kidney_reduced"])
    module: str = Field(examples=["B"])
    label: str | None = Field(examples=["kidney_any"])
    model_type: str | None = Field(examples=["logistic_regression"])
    version: str | None
    role: str = Field(
        description="primary | secondary (Module A lab-test prompt) | research | exploratory"
    )
    selected: bool = Field(description="The model selected by the pre-registered rules")
    primary: bool
    served_by_default: bool = Field(
        description="False for research (include_research_models) and exploratory models"
    )
    thresholds: dict[str, float] = Field(description="Stored validation thresholds")
    validation: dict[str, Any] = Field(description="Headline VALIDATION metrics from metadata")
    test: dict[str, Any] | None = Field(
        description="Headline held-out TEST metrics (Phase 07 dashboard); null if not evaluated"
    )
    evaluation_available: bool
    global_explanation_available: bool


class ModelList(BaseModel):
    disclaimer: str
    models: list[ModelInfo]


__all__ = ["ModelInfo", "ModelList"]
