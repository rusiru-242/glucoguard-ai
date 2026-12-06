"""Batch upload templates (CSV and Excel)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Response

from backend.app.deps import RegistryDep
from backend.app.services import templates as tpl

router = APIRouter(prefix="/templates", tags=["templates"])
Module = Literal["early-detection", "complications", "readmission", "combined"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _download(content: bytes, media: str, name: str) -> Response:
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})  # fmt: skip


@router.get(
    "/{module}.csv",
    summary="CSV template: header row + one fictional example row",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def template_csv(module: Module) -> Response:
    return _download(tpl.csv_bytes(module), "text/csv; charset=utf-8",
                     f"glucoguard_{module}_template.csv")  # fmt: skip


@router.get(
    "/{module}.xlsx",
    summary="Excel template: 'data' sheet (header + example) and a 'data_dictionary' sheet",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}}},
)
def template_xlsx(module: Module, reg: RegistryDep) -> Response:
    """The dictionary lists each column's type, unit, allowed values, range and which module
    needs it (core fields make a module `insufficient_data` when empty)."""
    return _download(tpl.xlsx_bytes(module, reg), XLSX, f"glucoguard_{module}_template.xlsx")
