"""The built React app served by the API process (FRONTEND_DIST, same-origin image)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.frontend import FrontendNotBuiltError
from backend.app.security import API_CSP, FRONTEND_CSP
from backend.app.services.registry import ModelRegistry, ModulePaths
from tests.backend.conftest import make_client, make_settings

INDEX = "<!doctype html><title>GlucoGuard AI</title><div id=root></div>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text(INDEX, encoding="utf-8")
    (d / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (d / "assets" / "index-abc123.css").write_text("body{}", encoding="utf-8")
    (d / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside dist", encoding="utf-8")
    return d


@pytest.fixture
def app_client(
    tmp_path: Path, dist: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> Iterator[TestClient]:
    with make_client(
        tmp_path / "api", module_paths, registry, frontend_dist=dist, cors_origins=""
    ) as c:
        yield c


def test_root_and_spa_routes_serve_index(app_client: TestClient) -> None:
    for path in ("/", "/assess", "/report", "/models/module_a.elevated_risk", "/batch"):
        r = app_client.get(path)
        assert r.status_code == 200, path
        assert r.text == INDEX
        assert r.headers["content-type"].startswith("text/html")
        assert r.headers["cache-control"] == "no-store"
        assert r.headers["content-security-policy"] == FRONTEND_CSP
        assert r.headers["x-frame-options"] == "DENY"


def test_assets_have_types_and_long_caching(app_client: TestClient) -> None:
    js = app_client.get("/assets/index-abc123.js")
    assert js.status_code == 200 and js.text == "console.log(1)"
    assert js.headers["content-type"].startswith("text/javascript")
    assert "immutable" in js.headers["cache-control"]
    assert js.headers["x-content-type-options"] == "nosniff"
    css = app_client.get("/assets/index-abc123.css")
    assert css.headers["content-type"].startswith("text/css")
    icon = app_client.get("/favicon.svg")
    assert icon.headers["content-type"].startswith("image/svg+xml")
    assert icon.headers["cache-control"] == "no-cache"


def test_missing_files_and_api_routes_are_404(app_client: TestClient) -> None:
    assert app_client.get("/assets/missing-123.js").status_code == 404
    r = app_client.get("/api/v1/no-such-route")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.headers["content-security-policy"] == API_CSP


def test_no_path_traversal(app_client: TestClient) -> None:
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"):
        r = app_client.get(path)
        assert "outside dist" not in r.text, path


def test_api_still_works_and_keeps_api_csp(app_client: TestClient) -> None:
    r = app_client.get("/api/v1/health")
    assert r.json() == {"status": "ok"}
    assert r.headers["content-security-policy"] == API_CSP
    assert app_client.get("/api/v1/models").status_code == 200


def test_same_origin_deployment_sends_no_cors_headers(app_client: TestClient) -> None:
    r = app_client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_still_works_when_configured(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry) as c:  # cors_origins localhost:5180
        r = c.get("/api/v1/health", headers={"Origin": "http://localhost:5180"})
        assert r.headers["access-control-allow-origin"] == "http://localhost:5180"


def test_frontend_dist_without_index_is_refused(tmp_path: Path) -> None:
    from backend.app.main import create_app

    with pytest.raises(FrontendNotBuiltError):
        create_app(make_settings(tmp_path, frontend_dist=tmp_path / "empty"))


def test_empty_frontend_dist_env_means_api_only(tmp_path: Path) -> None:
    assert make_settings(tmp_path, frontend_dist="").frontend_dist is None
