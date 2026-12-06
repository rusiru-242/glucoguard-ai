"""Response schemas for individual predictions (OpenAPI documentation).

The API returns exactly what the predictors return, plus ``model_versions``; these models
describe that output for the docs. They allow extra keys, and the endpoints do not filter
responses through them, so documentation can never change a prediction.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["ok", "not_applicable", "insufficient_data", "invalid"]
EXPLANATION_DOC = (
    "Patient-level explanation block (schema 1.1, documentation/api/explanation_schema.md). "
    "Show `direction` and `share` only, never raw contributions."
)


class _Open(BaseModel):
    model_config = ConfigDict(extra="allow", protected_namespaces=())


class Versions(_Open):
    model_versions: dict[str, str] = Field(
        description="{model id: version} of every model the response was built from",
        examples=[{"module_c.readmit_30d": "module_c-readmit_30d-c48b492a58"}],
    )


class EarlyDetectionResult(_Open):
    patient_id: str | None = None
    status: Status
    probability: float | None = Field(None, description="Calibrated estimate (elevated risk)")
    risk_category: str | None = None
    threshold: float | None = None
    model_version: str | None = None
    recommend_lab_test: bool | None = Field(
        None, description="Prompt to consider an HbA1c / fasting glucose test; not a diagnosis"
    )
    recommend_lab_test_text: str | None = None
    undiagnosed_diabetes_probability: float | None = None
    undiagnosed_diabetes_threshold: float | None = None
    secondary_model_version: str | None = None
    reasons: list[str] = []
    missing_optional_fields: list[str] = []
    notes: list[str] = []
    disclaimer: str
    explanation: dict[str, Any] | None = Field(None, description=EXPLANATION_DOC)
    lab_test_explanation: dict[str, Any] | None = Field(None, description=EXPLANATION_DOC)


class EarlyDetectionResponse(EarlyDetectionResult, Versions):
    pass


class ComplicationResult(_Open):
    status: Literal["ok", "insufficient_data"]
    label: str
    probability: float | None = None
    risk_category: str | None = None
    threshold: float
    validation_sensitivity: float
    validation_ppv: float
    model_version: str
    reasons: list[str] = []
    notes: list[str] = []
    research_model: bool | None = Field(None, description="Only on kidney_full")
    explanation: dict[str, Any] | None = Field(None, description=EXPLANATION_DOC)


class ComplicationsResult(_Open):
    patient_id: str | None = None
    status: Status
    complications: dict[str, ComplicationResult] = Field(
        description="kidney (reduced model), cardiovascular, eye, neuropathy; kidney_full only "
        "with include_research_models"
    )
    reasons: list[str] = []
    missing_optional_fields: list[str] = []
    notes: list[str] = []
    disclaimer: str
    exploratory: dict[str, Any] | None = Field(
        None, description="Exploratory cardiovascular-mortality model (include_exploratory)"
    )


class ComplicationsResponse(ComplicationsResult, Versions):
    pass


class ReadmissionResult(_Open):
    patient_id: str | None = None
    status: Status
    probability: float | None = None
    risk_category: str | None = Field(None, description="Lower / Average / High risk tier")
    risk_tier_validation_rate: float | None = None
    in_top_20_percent: bool | None = None
    primary_threshold: float | None = None
    capacity_threshold: float | None = None
    primary_validation_sensitivity: float | None = None
    primary_validation_ppv: float | None = None
    capacity_validation_sensitivity: float | None = None
    capacity_validation_ppv: float | None = None
    model_version: str | None = None
    reasons: list[str] = []
    missing_optional_fields: list[str] = []
    notes: list[str] = []
    disclaimer: str
    explanation: dict[str, Any] | None = Field(None, description=EXPLANATION_DOC)


class ReadmissionResponse(ReadmissionResult, Versions):
    pass


class InvalidModuleResult(_Open):
    status: Literal["invalid"]
    reasons: list[str]
    field_errors: list[dict[str, Any]]
    disclaimer: str


__all__ = [
    "ComplicationsResponse",
    "ComplicationsResult",
    "EarlyDetectionResponse",
    "EarlyDetectionResult",
    "InvalidModuleResult",
    "ReadmissionResponse",
    "ReadmissionResult",
]
