"""RUNTIME_PROFILE=render-free (Render free plan), CORS by regex and the lazy research models.

The profile changes how the API runs (thread jobs, batch caps, lazy research models), never
what it predicts: the last tests compare outputs with the default profile.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.config import RENDER_FREE, Settings
from backend.app.jobs import worker
from backend.app.schemas import examples as ex
from backend.app.services.registry import ModelRegistry, ModulePaths
from backend.app.services.templates import flatten_combined
from tests.backend.conftest import ROOT, make_client, make_settings
from tests.backend.helpers import API, csv_bytes, run_job, upload

PREVIEWS = r"^https://glucoguard-ai-[a-z0-9-]+-team\.vercel\.app$"


def _rows(row: dict[str, Any], n: int) -> bytes:
    return csv_bytes(pd.DataFrame([{**row, "patient_id": f"p{i}"} for i in range(n)]))


# ------------------------------------------------------------------ settings
def test_profile_sets_its_defaults(tmp_path: Path) -> None:
    s = Settings(_env_file=None, runtime_profile="render-free", database_url="sqlite://")
    for name, value in RENDER_FREE.items():
        assert getattr(s, name) == value, name
    default = Settings(_env_file=None, database_url="sqlite://")
    assert default.job_executor == "process" and default.batch_explain_default == "high_risk"
    assert default.lazy_research_models is False and default.explain_high_risk_max_rows is None


def test_explicit_values_win_over_the_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUNTIME_PROFILE", "render-free")
    monkeypatch.setenv("MAX_BATCH_ROWS", "500")
    monkeypatch.setenv("BATCH_EXPLAIN_DEFAULT", "high_risk")
    s = Settings(_env_file=None, database_url="sqlite://")
    assert s.max_batch_rows == 500 and s.batch_explain_default == "high_risk"
    assert s.job_executor == "thread" and s.explain_high_risk_max_rows == 200


@pytest.mark.parametrize(
    "regex",
    [
        r"https://x\.vercel\.app",
        r"^https://x\.vercel\.app",
        r"^http://x\.vercel\.app$",
        "^https://(",
    ],
)
def test_cors_regex_must_be_anchored_https(regex: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite://", cors_origin_regex=regex)


def test_empty_cors_regex_means_none() -> None:
    assert (
        Settings(_env_file=None, database_url="sqlite://", cors_origin_regex=" ").cors_origin_regex
        is None
    )


# ------------------------------------------------------------------ CORS
def test_cors_allows_the_production_url_and_matching_previews(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    prod = "https://glucoguard-ai-team.vercel.app"
    with make_client(
        tmp_path, module_paths, registry, cors_origins=prod, cors_origin_regex=PREVIEWS
    ) as c:
        allowed = [
            prod,
            "https://glucoguard-ai-a1b2c3d4e-team.vercel.app",
            "https://glucoguard-ai-git-feat-x-team.vercel.app",
        ]
        for origin in allowed:
            r = c.get(f"{API}/health", headers={"Origin": origin})
            assert r.headers.get("access-control-allow-origin") == origin, origin
        denied = [
            "https://glucoguard-ai-x-other.vercel.app",
            "https://evil.example",
            "https://glucoguard-ai-x-team.vercel.app.evil.example",
            "http://glucoguard-ai-x-team.vercel.app",
        ]
        for origin in denied:
            r = c.get(f"{API}/health", headers={"Origin": origin})
            assert "access-control-allow-origin" not in r.headers, origin
        pre = c.options(
            f"{API}/predict/combined",
            headers={
                "Origin": allowed[1],
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert pre.status_code == 200
        assert pre.headers["access-control-allow-origin"] == allowed[1]


def test_no_cors_without_origins_or_regex(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    with make_client(tmp_path, module_paths, registry, cors_origins="") as c:
        r = c.get(f"{API}/health", headers={"Origin": "https://glucoguard-ai-team.vercel.app"})
        assert "access-control-allow-origin" not in r.headers


# ------------------------------------------------------------------ batch limits
@pytest.fixture
def free(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> Iterator[TestClient]:
    with make_client(
        tmp_path,
        module_paths,
        registry,
        runtime_profile="render-free",
        _env_file=None,
        batch_chunk_rows=500,
    ) as c:
        yield c


def test_limits_endpoint(free: TestClient) -> None:
    body = free.get(f"{API}/limits").json()
    assert body == {
        "runtime_profile": "render-free",
        "max_upload_mb": 10.0,
        "max_batch_rows": 1000,
        "batch_explain_default": "none",
        "explain_high_risk_max_rows": 200,
        "explain_all_c_enabled": False,
        "explain_all_max_rows_c": 1000,
    }


def test_default_explain_is_none_on_the_free_profile(free: TestClient) -> None:
    job = run_job(free, "early-detection", _rows(ex.EARLY_DETECTION, 3))
    assert job["explain"] == "none"


def test_high_risk_is_capped_at_200_rows(free: TestClient) -> None:
    ok = run_job(free, "early-detection", _rows(ex.EARLY_DETECTION, 200), explain="high_risk")
    assert ok["explain"] == "high_risk"
    r = upload(free, "early-detection", _rows(ex.EARLY_DETECTION, 201), explain="high_risk")
    assert r.status_code == 422
    assert r.json()["type"].endswith("explain-cap")
    assert "200 rows" in r.json()["detail"] and "201" in r.json()["detail"]


@pytest.mark.parametrize("module", ["readmission", "combined"])
def test_explain_all_is_disabled_for_module_c_rows(free: TestClient, module: str) -> None:
    row = ex.READMISSION if module == "readmission" else flatten_combined(ex.COMBINED)
    r = upload(free, module, _rows(row, 2), explain="all")
    assert r.status_code == 422
    body = r.json()
    assert body["type"].endswith("explain-disabled")
    assert "readmission (Module C)" in body["detail"] and "explain=none" in body["detail"]


def test_explain_all_still_works_without_module_c_rows(free: TestClient) -> None:
    job = run_job(free, "early-detection", _rows(ex.EARLY_DETECTION, 2), explain="all")
    assert job["explain"] == "all"


def test_batch_row_limit_is_1000(free: TestClient) -> None:
    r = upload(free, "early-detection", _rows(ex.EARLY_DETECTION, 1001), explain="none")
    assert r.status_code == 422 and r.json()["type"].endswith("row-limit")
    job = run_job(free, "early-detection", _rows(ex.EARLY_DETECTION, 1000), explain="none")
    assert job["rows_total"] == 1000


def test_default_profile_keeps_high_risk_default(client: TestClient) -> None:
    job = run_job(client, "early-detection", _rows(ex.EARLY_DETECTION, 2))
    assert job["explain"] == "high_risk"


def test_memory_is_released_after_jobs(free: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(worker, "release_memory", lambda: calls.append(1))
    run_job(free, "early-detection", _rows(ex.EARLY_DETECTION, 2))
    assert calls == [1]


def test_release_memory_runs_on_any_platform() -> None:
    worker.release_memory()  # gc everywhere; malloc_trim only on Linux


# ------------------------------------------------------------------ lazy research models
@pytest.fixture(scope="module")
def lazy(module_paths: dict[str, ModulePaths]) -> ModelRegistry:
    reg = ModelRegistry.load(ROOT, module_paths, lazy_research=True, explain_n_jobs=1)
    reg.warm()
    return reg


def test_research_models_are_not_loaded_at_startup(lazy: ModelRegistry) -> None:
    fresh = ModelRegistry.load(ROOT, lazy.paths, lazy_research=True)
    assert not fresh.b.research_loaded and not fresh.b.survival_loaded


def test_lazy_descriptions_equal_the_eager_ones(
    lazy: ModelRegistry, registry: ModelRegistry
) -> None:
    fresh = ModelRegistry.load(ROOT, lazy.paths, lazy_research=True)
    assert fresh.describe() == registry.describe()
    assert fresh.all_versions() == registry.all_versions()
    assert fresh.high_risk_categories() == registry.high_risk_categories()
    assert not fresh.b.research_loaded and not fresh.b.survival_loaded


def test_explanations_run_in_process(lazy: ModelRegistry) -> None:
    lazy.ensure_research(True, True)
    assert lazy.b.research_loaded and lazy.b.survival_loaded
    assert {e.n_jobs for e in lazy.explainers()} == {1}


def test_lazy_profile_gives_identical_predictions(
    tmp_path: Path, module_paths: dict[str, ModulePaths], registry: ModelRegistry
) -> None:
    params = {"explain": "true", "include_research_models": "true", "include_exploratory": "true"}
    bodies = {}
    for name, overrides in (
        ("default", {"_env_file": None}),
        ("free", {"runtime_profile": "render-free", "_env_file": None}),
    ):
        settings = make_settings(tmp_path / name, **overrides)
        from backend.app.main import create_app

        with TestClient(create_app(settings, module_paths=module_paths)) as c:
            assert not c.app.state.registry.b.research_loaded or name == "default"  # type: ignore[attr-defined]
            r = c.post(f"{API}/predict/complications", json=ex.COMPLICATIONS, params=params)
            assert r.status_code == 200, r.json()
            body = r.json()
            body.pop("request_id", None)
            bodies[name] = body
            combined = c.post(f"{API}/predict/combined", json=ex.COMBINED, params={"explain": True})
            assert combined.status_code == 200
            out = combined.json()
            out.pop("request_id", None)
            bodies[name + "_combined"] = out
    assert bodies["default"] == bodies["free"]
    assert bodies["default_combined"] == bodies["free_combined"]
    assert registry is not None


def test_lazy_load_fails_fast_on_missing_research_files(
    tmp_path: Path, module_paths: dict[str, ModulePaths]
) -> None:
    import shutil

    from backend.app.services.registry import RegistryError

    b = tmp_path / "module_b"
    shutil.copytree(module_paths["B"].models_dir, b)
    (b / "kidney" / "model.joblib").unlink()
    paths = {**module_paths, "B": ModulePaths(b, module_paths["B"].root)}
    with pytest.raises(RegistryError, match="no model file"):
        ModelRegistry.load(ROOT, paths, lazy_research=True)
