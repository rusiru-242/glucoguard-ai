"""Health, readiness, API key, CORS, request ID, problem+json errors, migrations."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from backend.app.db.models import Base
from backend.app.db.session import make_engine, upgrade
from backend.app.schemas import examples as ex
from backend.app.services.registry import ModelRegistry, ModulePaths, RegistryError
from tests.backend.conftest import make_client
from tests.backend.helpers import API


def test_health_and_ready(client: TestClient, registry: ModelRegistry) -> None:
    assert client.get(f"{API}/health").json() == {"status": "ok"}
    r = client.get(f"{API}/ready").json()
    assert r["ready"] is True
    assert r["models"] == registry.all_versions()
    assert len(r["models"]) == 9


def _broken_paths(tmp: Path, paths: dict[str, ModulePaths]) -> dict[str, ModulePaths]:
    a = paths["A"]
    copy = tmp / "a_models"
    shutil.copytree(a.models_dir, copy)
    (copy / "elevated_risk" / "model.joblib").unlink()
    return {**paths, "A": ModulePaths(copy, a.root)}


def test_ready_false_when_a_model_is_missing(
    tmp_path: Path, module_paths: dict[str, ModulePaths]
) -> None:
    broken = _broken_paths(tmp_path, module_paths)
    with make_client(tmp_path, broken, fail_fast=False) as c:
        r = c.get(f"{API}/ready")
        assert r.status_code == 503
        assert r.json()["ready"] is False and "model.joblib" in r.json()["detail"]
        p = c.post(f"{API}/predict/early-detection", json=ex.EARLY_DETECTION)
        assert p.status_code == 503 and p.json()["title"] == "Models not loaded"


def test_fail_fast_stops_startup(tmp_path: Path, module_paths: dict[str, ModulePaths]) -> None:
    broken = _broken_paths(tmp_path, module_paths)
    with pytest.raises(RegistryError), make_client(tmp_path, broken, fail_fast=True):
        pass


def test_changed_model_file_fails_hash_check(
    tmp_path: Path, module_paths: dict[str, ModulePaths]
) -> None:
    broken = _broken_paths(tmp_path, module_paths)
    src = module_paths["A"].models_dir / "elevated_risk" / "model.joblib"
    dest = broken["A"].models_dir / "elevated_risk" / "model.joblib"
    dest.write_bytes(src.read_bytes() + b"x")
    with pytest.raises(RegistryError, match="does not match"):
        ModelRegistry.load(Path("."), broken)


def test_api_key_on_and_off(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, api_key="s3cret-key") as c:
        assert c.get(f"{API}/health").status_code == 200  # liveness stays open
        assert c.get(f"{API}/ready").status_code == 200
        r = c.get(f"{API}/models")
        assert r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
        assert c.get(f"{API}/models", headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.get(f"{API}/models", headers={"X-API-Key": "s3cret-key"}).status_code == 200
        body = c.post(
            f"{API}/predict/early-detection",
            json=ex.EARLY_DETECTION,
            headers={"X-API-Key": "s3cret-key"},
        )
        assert body.status_code == 200
    with make_client(tmp_path / "off", module_paths, registry) as c:
        assert c.get(f"{API}/models").status_code == 200


def test_cors_headers(client: TestClient) -> None:
    pre = client.options(
        f"{API}/predict/combined",
        headers={
            "Origin": "http://localhost:5180",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-api-key",
        },
    )
    assert pre.status_code == 200
    assert pre.headers["access-control-allow-origin"] == "http://localhost:5180"
    r = client.get(f"{API}/health", headers={"Origin": "http://localhost:5180"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5180"
    assert "x-request-id" in r.headers["access-control-expose-headers"].lower()
    other = client.get(f"{API}/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_request_id_is_echoed_or_generated(client: TestClient) -> None:
    r = client.get(f"{API}/health", headers={"X-Request-ID": "my-req-1"})
    assert r.headers["x-request-id"] == "my-req-1"
    gen = client.get(f"{API}/health", headers={"X-Request-ID": "bad id with spaces"})
    assert gen.headers["x-request-id"] != "bad id with spaces"
    assert len(gen.headers["x-request-id"]) == 32


def test_errors_are_problem_json(client: TestClient) -> None:
    r = client.get(f"{API}/nope", headers={"X-Request-ID": "rid-404"})
    assert r.status_code == 404 and r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert set(body) == {"type", "title", "status", "detail", "field_errors", "request_id"}
    assert body["request_id"] == "rid-404"
    bad = client.post(f"{API}/predict/early-detection", json={"age_years": "old", "foo": 1})
    assert bad.status_code == 422
    locs = {tuple(e["loc"]) for e in bad.json()["field_errors"]}
    assert ("age_years",) in locs and ("foo",) in locs
    assert all("input" not in e for e in bad.json()["field_errors"])  # values never echoed


def test_openapi_has_tags_and_examples(client: TestClient) -> None:
    spec = client.get(f"{API}/openapi.json").json()
    tags = {t["name"] for t in spec["tags"]}
    assert {"module A - early detection", "combined", "batch"} <= tags
    op = spec["paths"][f"{API}/predict/combined"]["post"]
    assert op["summary"]
    examples = op["requestBody"]["content"]["application/json"]["examples"]
    assert {"diagnosed_with_encounter", "undiagnosed"} <= set(examples)
    assert client.get(f"{API}/docs").status_code == 200


def test_migration_matches_models() -> None:
    engine = make_engine("sqlite://")
    upgrade(engine)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
