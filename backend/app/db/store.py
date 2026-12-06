"""Writes prediction records and audit entries.

Records hold outputs, the caller-supplied pseudonymous ``patient_id`` and model versions; inputs
only when ``STORE_INPUTS=true``. Audit entries hold the endpoint, request ID, module and counts,
never patient data.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import API_PREFIX
from backend.app.db.models import AuditLog, PredictionRecord
from backend.app.services.jsonsafe import plain

COMBINED_KEYS = {"early_detection": "A", "complications": "B", "readmission": "C"}


def endpoint_of(request: Request) -> str:
    route = request.scope.get("route")
    path = str(getattr(route, "path", None) or request.url.path)
    if not path.startswith(API_PREFIX):
        path = API_PREFIX + path
    return f"{request.method} {path}"


def request_id_of(request: Request) -> str | None:
    rid = request.scope.get("state", {}).get("request_id")
    return str(rid) if rid else None


class RecordStore:
    def __init__(self, sessions: sessionmaker[Session], store_inputs: bool) -> None:
        self.sessions = sessions
        self.store_inputs = store_inputs

    # ------------------------------------------------------------------ audit
    def audit(
        self,
        endpoint: str,
        request_id: str | None = None,
        module: str | None = None,
        status_code: int | None = 200,
        rows: int | None = None,
        counts: dict[str, int] | None = None,
        job_id: str | None = None,
    ) -> None:
        with self.sessions.begin() as s:
            s.add(
                AuditLog(
                    endpoint=endpoint[:120],
                    request_id=request_id,
                    module=module,
                    status_code=status_code,
                    rows=rows,
                    counts={str(k): int(v) for k, v in (counts or {}).items()},
                    job_id=job_id,
                )
            )

    # ------------------------------------------------------------------ individual
    def _record(
        self,
        module: str,
        output: dict[str, Any],
        inputs: dict[str, Any] | None,
        versions: dict[str, Any],
        request_id: str | None,
        job_id: str | None = None,
        row: int | None = None,
    ) -> PredictionRecord:
        pid = output.get("patient_id")
        return PredictionRecord(
            job_id=job_id,
            row=row,
            module=module,
            patient_id=None if pid is None else str(pid)[:100],
            status=str(output.get("status")),
            outputs=plain(output),
            inputs=plain(inputs) if self.store_inputs and inputs is not None else None,
            model_versions=dict(versions),
            request_id=request_id,
        )

    def save_individual(
        self, request: Request, module: str, output: dict[str, Any], inputs: dict[str, Any]
    ) -> None:
        rid = request_id_of(request)
        out = {k: v for k, v in output.items() if k != "model_versions"}
        with self.sessions.begin() as s:
            s.add(self._record(module, out, inputs, output.get("model_versions", {}), rid))
        self.audit(endpoint_of(request), rid, module, 200, 1, {str(output.get("status")): 1})

    def save_combined(
        self, request: Request, output: dict[str, Any], inputs: dict[str, Any]
    ) -> None:
        rid = request_id_of(request)
        versions = output.get("model_versions", {})
        counts: Counter[str] = Counter()
        with self.sessions.begin() as s:
            for key, res in output["modules"].items():
                module = COMBINED_KEYS[key]
                prefix = f"module_{module.lower()}."
                v = {k: x for k, x in versions.items() if k.startswith(prefix)}
                rec = {"patient_id": output.get("patient_id"), **res}
                s.add(self._record(module, rec, inputs, v, rid))
                counts[f"{module}:{res.get('status')}"] += 1
        self.audit(endpoint_of(request), rid, "combined", 200, 1, dict(counts))

    # ------------------------------------------------------------------ batch
    def save_batch_rows(
        self,
        job_id: str,
        module: str,
        rows: list[dict[str, Any]],
        versions: dict[str, Any],
        inputs: list[dict[str, Any]] | None = None,
    ) -> None:
        with self.sessions.begin() as s:
            s.add_all(
                self._record(
                    module,
                    r,
                    inputs[i] if inputs is not None else None,
                    versions,
                    None,
                    job_id=job_id,
                    row=int(r.get("row", i + 1)),
                )
                for i, r in enumerate(rows)
            )


__all__ = ["RecordStore", "endpoint_of", "request_id_of"]
