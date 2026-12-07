"""Upload templates: CSV / XLSX download, data dictionary, and round-trip through a batch job."""

from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.services.templates import columns, required_columns
from shared.utilities.io import plain_column
from tests.backend.helpers import API, run_job, wait_job

MODULES = ["early-detection", "complications", "readmission", "combined"]


@pytest.mark.parametrize("module", MODULES)
@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_template_round_trip(client: TestClient, module: str, fmt: str) -> None:
    r = client.get(f"{API}/templates/{module}.{fmt}")
    assert r.status_code == 200
    assert f"{module}_template.{fmt}" in r.headers["content-disposition"]
    if fmt == "csv":
        df = pd.read_csv(io.BytesIO(r.content))
    else:
        book = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
        assert set(book) == {"data", "data_dictionary", "about"}
        dd = book["data_dictionary"]
        assert list(dd["column"]) == columns(module)
        assert {"type", "unit", "allowed_values", "used_for", "required_for", "description"} <= set(
            dd.columns
        )
        req = dd.set_index("column")["required_for"].fillna("")
        assert {c for c, v in req.items() if v} == set(required_columns(module))
        assert "Research prototype" in " ".join(book["about"].astype(str).iloc[:, 0])
        df = book["data"]
    # required columns carry a trailing "*"; the upload reads them as the plain field names
    marked = {c[:-1] for c in df.columns if c.endswith("*")}
    assert marked == set(required_columns(module)) and marked
    assert [plain_column(c) for c in df.columns] == columns(module) and len(df) == 1
    job = run_job(client, module, r.content, f"template.{fmt}", explain="none")
    counts = job["counts"]
    if module == "combined":
        assert counts["A"] == {"not_applicable": 1}  # the example patient is diagnosed
        assert counts["B"] == {"ok": 1} and counts["C"] == {"ok": 1}
    else:
        assert counts == {"ok": 1}, counts


def test_unknown_template_is_422(client: TestClient) -> None:
    assert client.get(f"{API}/templates/nope.csv").status_code == 422


def test_extra_columns_are_ignored(client: TestClient) -> None:
    """The predictors score only their own fields; an extra column does not change the row."""
    csv = client.get(f"{API}/templates/early-detection.csv").content.decode("utf-8")
    lines = csv.strip().splitlines()
    extra = f"{lines[0]},my_note\n{lines[1]},hello\n".encode()
    r = client.post(f"{API}/batch/early-detection", files={"file": ("t.csv", extra, "text/csv")})
    assert r.status_code == 202
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "done" and job["counts"] == {"ok": 1}
