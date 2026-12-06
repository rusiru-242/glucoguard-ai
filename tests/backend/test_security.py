"""Phase 11 security: headers, rate limiting, upload hardening, formula injection, no leaks."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.schemas import examples as ex
from backend.app.security import API_CSP, TokenBuckets
from backend.app.services.export import escape_cell, escape_formulas
from backend.app.services.registry import ModelRegistry, ModulePaths
from tests.backend.conftest import make_client, make_settings
from tests.backend.helpers import API, csv_bytes, run_job, upload, wait_job, xlsx_bytes

A_ROW = {**ex.EARLY_DETECTION, "patient_id": "p1"}


# --- security headers --------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/health", "/models", "/templates/early-detection.csv"])
def test_security_headers_on_api_routes(client: TestClient, path: str) -> None:
    r = client.get(f"{API}{path}")
    assert r.status_code == 200
    h = r.headers
    assert h["content-security-policy"] == API_CSP
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["referrer-policy"] == "no-referrer"
    assert h["x-frame-options"] == "DENY"
    assert "set-cookie" not in h
    assert "strict-transport-security" not in h  # off unless HSTS=true (HTTPS deployments)


def test_security_headers_on_errors_and_predictions(client: TestClient) -> None:
    for r in (
        client.get(f"{API}/nope"),
        client.post(f"{API}/predict/early-detection", json={"age_years": "x"}),
        client.post(f"{API}/predict/early-detection", json=ex.EARLY_DETECTION),
    ):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["cache-control"] == "no-store"
        assert "set-cookie" not in r.headers


def test_docs_csp_allows_the_docs_page_only(client: TestClient) -> None:
    csp = client.get(f"{API}/docs").headers["content-security-policy"]
    assert "cdn.jsdelivr.net" in csp and "frame-ancestors 'none'" in csp
    assert "jsdelivr" not in client.get(f"{API}/health").headers["content-security-policy"]


def test_hsts_when_enabled(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, hsts=True) as c:
        assert "max-age=" in c.get(f"{API}/health").headers["strict-transport-security"]


# --- rate limiting -----------------------------------------------------------------------------


@pytest.fixture
def limited(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> Iterator[TestClient]:
    with make_client(
        tmp_path,
        module_paths,
        registry,
        rate_limit_enabled=True,
        rate_limit_per_minute=3,
        rate_limit_batch_per_minute=1,
    ) as c:
        yield c


def test_rate_limit_returns_429_with_retry_after(limited: TestClient) -> None:
    codes = [limited.get(f"{API}/models").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = limited.post(f"{API}/predict/early-detection", json=ex.EARLY_DETECTION)
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["type"].endswith("rate-limited")
    # health / readiness and docs are exempt (probes must not be throttled)
    assert all(limited.get(f"{API}/health").status_code == 200 for _ in range(10))


def test_batch_uploads_have_a_stricter_bucket(limited: TestClient) -> None:
    first = upload(limited, "early-detection", csv_bytes(pd.DataFrame([A_ROW])))
    assert first.status_code == 202
    second = upload(limited, "early-detection", csv_bytes(pd.DataFrame([A_ROW])))
    assert second.status_code == 429 and "retry-after" in second.headers
    # polling the job uses the general bucket, not the upload one
    assert limited.get(f"{API}/batch/jobs/{first.json()['job_id']}").status_code == 200


def test_rate_limit_disabled_by_setting(client: TestClient) -> None:
    assert all(client.get(f"{API}/models").status_code == 200 for _ in range(30))


def test_token_bucket_refills_and_is_per_key() -> None:
    b = TokenBuckets(per_minute=60)  # 1 token per second, burst 60
    assert all(b.take("a", now=0.0) == 0 for _ in range(60))
    assert b.take("a", now=0.0) == pytest.approx(1.0)
    assert b.take("b", now=0.0) == 0  # another client is unaffected
    assert b.take("a", now=1.0) == 0  # refilled one token


def test_token_bucket_evicts_when_full() -> None:
    b = TokenBuckets(per_minute=60, max_keys=10)
    for i in range(25):
        b.take(f"k{i}", now=float(i))
    assert len(b._buckets) <= 10


def test_forwarded_for_only_when_trusted(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    hdr = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
    common = {"rate_limit_enabled": True, "rate_limit_per_minute": 1}
    with make_client(tmp_path / "u", module_paths, registry, **common) as c:
        # untrusted: spoofed header ignored, all requests share the socket peer's bucket
        assert c.get(f"{API}/models", headers=hdr).status_code == 200
        assert c.get(f"{API}/models", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 429
    with make_client(
        tmp_path / "t", module_paths, registry, trust_proxy_headers=True, **common
    ) as c:
        assert c.get(f"{API}/models", headers=hdr).status_code == 200
        assert c.get(f"{API}/models", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 200
        assert c.get(f"{API}/models", headers=hdr).status_code == 429


def test_forwarded_for_left_entries_cannot_be_spoofed(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    """The proxy appends the real address; whatever the client put before it is ignored."""
    common = {"rate_limit_enabled": True, "rate_limit_per_minute": 1, "trust_proxy_headers": True}
    with make_client(tmp_path / "one", module_paths, registry, **common) as c:
        first = {"X-Forwarded-For": "1.1.1.1, 198.51.100.7"}
        spoof = {"X-Forwarded-For": "2.2.2.2, 198.51.100.7"}
        assert c.get(f"{API}/models", headers=first).status_code == 200
        assert c.get(f"{API}/models", headers=spoof).status_code == 429
    with make_client(tmp_path / "two", module_paths, registry, trusted_proxy_hops=2, **common) as c:
        # two proxies (e.g. CDN + router): the client is the second entry from the right
        a = {"X-Forwarded-For": "9.9.9.9, 198.51.100.7, 10.0.0.2"}
        b = {"X-Forwarded-For": "8.8.8.8, 198.51.100.8, 10.0.0.2"}
        assert c.get(f"{API}/models", headers=a).status_code == 200
        assert c.get(f"{API}/models", headers=b).status_code == 200
        assert c.get(f"{API}/models", headers=a).status_code == 429


# --- upload hardening --------------------------------------------------------------------------


def _xlsx_with(extra: dict[str, bytes], content_types_patch: bytes | None = None) -> bytes:
    """A real workbook with extra zip parts (and optionally a patched [Content_Types].xml)."""
    src = zipfile.ZipFile(io.BytesIO(xlsx_bytes(pd.DataFrame([A_ROW]))))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            data = src.read(info)
            if info.filename == "[Content_Types].xml" and content_types_patch:
                data = data.replace(b"</Types>", content_types_patch + b"</Types>")
            z.writestr(info, data)
        for name, data in extra.items():
            z.writestr(name, data)
    return out.getvalue()


@pytest.mark.parametrize("name", ["data.xlsm", "data.xls", "data.xlsb", "data.csv.exe", "data"])
def test_macro_and_other_extensions_are_415(client: TestClient, name: str) -> None:
    r = upload(client, "early-detection", xlsx_bytes(pd.DataFrame([A_ROW])), name)
    assert r.status_code == 415


def test_xlsx_with_vba_project_is_415(client: TestClient) -> None:
    r = upload(client, "early-detection", _xlsx_with({"xl/vbaProject.bin": b"\x00" * 64}), "a.xlsx")
    assert r.status_code == 415 and "macro" in r.json()["detail"].lower()


def test_xlsx_with_macro_content_type_is_415(client: TestClient) -> None:
    patch = (
        b'<Override PartName="/xl/workbook.xml" '
        b'ContentType="application/vnd.ms-excel.sheet.macroEnabled.main+xml"/>'
    )
    r = upload(client, "early-detection", _xlsx_with({}, patch), "a.xlsx")
    assert r.status_code == 415


@pytest.mark.parametrize("part", ["xl/embeddings/oleObject1.bin", "xl/externalLinks/link1.xml"])
def test_xlsx_with_embedded_objects_or_links_is_415(client: TestClient, part: str) -> None:
    assert upload(client, "early-detection", _xlsx_with({part: b"x"}), "a.xlsx").status_code == 415


def test_xlsx_zip_bomb_is_413(client: TestClient) -> None:
    bomb = _xlsx_with({"xl/media/pad.bin": b"\x00" * (8 * 1024 * 1024)})  # ratio ~1000:1
    assert len(bomb) < 100_000
    r = upload(client, "early-detection", bomb, "a.xlsx")
    assert r.status_code == 413 and "zip bomb" in r.json()["detail"]


def test_xlsx_unpacked_size_limit_is_413(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, max_xlsx_unpacked_mb=0.001) as c:
        r = upload(c, "early-detection", xlsx_bytes(pd.DataFrame([A_ROW])), "a.xlsx")
        assert r.status_code == 413


def test_xlsx_cell_limit_is_413(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    df = pd.DataFrame([A_ROW] * 20)
    with make_client(tmp_path, module_paths, registry, max_xlsx_cells=100) as c:
        r = upload(c, "early-detection", xlsx_bytes(df), "a.xlsx")
        assert r.status_code == 413 and "cells" in r.json()["detail"]
        assert not any((c.app.state.jobs_dir).rglob("*.xlsx"))  # type: ignore[attr-defined]


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_column_limit_is_422(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry, fmt: str
) -> None:
    row = {**A_ROW, **{f"extra_{i}": i for i in range(40)}}
    content = csv_bytes(pd.DataFrame([row])) if fmt == "csv" else xlsx_bytes(pd.DataFrame([row]))
    with make_client(tmp_path, module_paths, registry, max_upload_columns=30) as c:
        r = upload(c, "early-detection", content, f"a.{fmt}")
        assert r.status_code == 422 and r.json()["type"].endswith("column-limit")


def test_non_utf8_csv_is_415_even_after_the_first_64k(client: TestClient) -> None:
    good = csv_bytes(pd.DataFrame([A_ROW] * 800))
    assert len(good) > 65536
    bad = good + "p2,Zoë\n".encode("latin-1")
    r = upload(client, "early-detection", bad)
    assert r.status_code == 415 and "UTF-8" in r.json()["detail"]
    assert upload(client, "early-detection", b"age_years\x00\n1\n").status_code == 415


def test_utf8_bom_and_non_ascii_ids_round_trip(client: TestClient) -> None:
    df = pd.DataFrame([{**A_ROW, "patient_id": "Zoë-東京-1"}])
    job = run_job(client, "early-detection", b"\xef\xbb\xbf" + csv_bytes(df))
    r = client.get(f"{API}/batch/jobs/{job['job_id']}/results")
    assert "Zoë-東京-1" in r.content.decode("utf-8")


def test_text_file_named_xlsx_and_zip_named_csv_are_415(client: TestClient) -> None:
    assert upload(client, "early-detection", b"a,b\n1,2\n", "a.xlsx").status_code == 415
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as z:
        z.writestr("a.csv", "a\n1\n")
    assert upload(client, "early-detection", zipped.getvalue(), "a.csv").status_code == 415


# --- formula injection in downloads ------------------------------------------------------------


def test_escape_cell_rules() -> None:
    for risky in ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"]:
        assert escape_cell(risky) == "'" + risky
    for safe in ["p1", "Lower risk", "", "O'Brien", -1.5, 3, None]:
        assert escape_cell(safe) == safe
    df = pd.DataFrame({"s": ["=x", "ok"], "n": [-1.0, 2.0]})
    out = escape_formulas(df)
    assert out["s"].tolist() == ["'=x", "ok"] and out["n"].tolist() == [-1.0, 2.0]
    assert df["s"].tolist() == ["=x", "ok"]  # input not modified


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_downloads_neutralise_formulas(client: TestClient, fmt: str) -> None:
    ids = ['=HYPERLINK("http://example.invalid","x")', "+1", "-2", "@cmd", "safe"]
    df = pd.DataFrame([{**A_ROW, "patient_id": i} for i in ids])
    job = run_job(client, "early-detection", csv_bytes(df))
    r = client.get(f"{API}/batch/jobs/{job['job_id']}/results", params={"format": fmt})
    assert r.status_code == 200
    if fmt == "csv":
        got = pd.read_csv(io.BytesIO(r.content), dtype={"patient_id": str})
    else:
        got = pd.read_excel(io.BytesIO(r.content), sheet_name="results", dtype={"patient_id": str})
    assert got["patient_id"].tolist() == ["'" + i for i in ids[:4]] + ["safe"]
    assert got["probability"].dtype.kind == "f"  # numbers stay numbers


# --- no leaks in error responses ---------------------------------------------------------------


# a fake DSN, assembled at runtime so no credential-shaped literal is committed
SECRET = "postgresql://" + ":".join(["user", "hunter2"]) + "@db.internal/app"


def test_unhandled_error_is_generic(
    tmp_path: Path,
    module_paths: dict[str, ModulePaths],
    registry: ModelRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.routers import predict

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(f"{SECRET} at {Path(__file__).resolve()} SELECT * FROM records")

    monkeypatch.setattr(predict.svc, "early_detection", boom)
    app = create_app(make_settings(tmp_path), registry=registry, module_paths=module_paths)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post(f"{API}/predict/early-detection", json=ex.EARLY_DETECTION)
    assert r.status_code == 500
    _assert_no_leak(r.text)
    assert r.json()["detail"] == "An unexpected error occurred."
    assert r.headers["content-type"].startswith("application/problem+json")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-request-id"]


def test_validation_errors_do_not_echo_values(client: TestClient) -> None:
    r = client.post(f"{API}/predict/early-detection", json={**ex.EARLY_DETECTION, "bmi": SECRET})
    assert r.status_code == 422
    _assert_no_leak(r.text)


def test_failed_job_reason_has_no_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.services import batch as batch_service

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(f"{SECRET} {Path(__file__).resolve()}")

    monkeypatch.setattr(batch_service, "run_chunk", boom)
    r = upload(client, "early-detection", csv_bytes(pd.DataFrame([A_ROW])))
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "failed"
    _assert_no_leak(str(job))


def _assert_no_leak(text: str) -> None:
    lowered = text.lower()
    for bad in ("traceback", "hunter2", "db.internal", "select *", 'file "', ".py", "\\users\\"):
        assert bad not in lowered, bad
    assert str(Path(__file__).resolve().parents[2]).lower() not in lowered
