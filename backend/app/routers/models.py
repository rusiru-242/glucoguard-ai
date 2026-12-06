"""Model catalogue, evaluation dashboard data and global explanations (read-only files)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Path
from fastapi.responses import FileResponse

from backend.app.deps import RegistryDep
from backend.app.errors import APIError
from backend.app.schemas.models import ModelList
from backend.app.services.disclaimer import DISCLAIMER

router = APIRouter(prefix="/models", tags=["models"])
ModelId = Path(
    pattern=r"^module_[abc]\.[a-z0-9_]{1,64}$",
    description="Model id, e.g. module_a.elevated_risk",
    examples=["module_c.readmit_30d"],
)


@router.get("", summary="List served models with versions, thresholds and headline metrics",
            response_model=ModelList)  # fmt: skip
def list_models(reg: RegistryDep) -> dict[str, Any]:
    """Validation metrics come from each model's metadata.json; test metrics from the Phase 07
    evaluation dashboard (`reports/evaluation/dashboard/index.json`). Nothing is recomputed."""
    return {"disclaimer": DISCLAIMER, "models": reg.describe()}


def _file(path: Any, what: str, model_id: str) -> FileResponse:
    if not path.exists():
        raise APIError(404, "Not found", f"No {what} for model {model_id!r}.", "not-found")
    json.loads(path.read_text(encoding="utf-8"))  # never serve a corrupt file
    return FileResponse(path, media_type="application/json")


@router.get(
    "/{model_id}/evaluation",
    summary="Held-out test evaluation (ROC, PR, calibration, DCA, confusion matrices, subgroups)",
    response_description="Dashboard JSON, schema in documentation/evaluation_dashboard_schema.md",
)
def evaluation(model_id: str = ModelId, *, reg: RegistryDep) -> FileResponse:
    return _file(reg.evaluation_path(model_id), "evaluation", model_id)


@router.get(
    "/{model_id}/explanations/global",
    summary="Global SHAP summary (TRAIN background, VALIDATION rows)",
    response_description="global_importance.json written by scripts/explain_models.py",
)
def global_explanation(model_id: str = ModelId, *, reg: RegistryDep) -> FileResponse:
    return _file(reg.global_explanation_path(model_id), "global explanation", model_id)
