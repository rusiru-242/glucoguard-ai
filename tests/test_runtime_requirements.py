"""The container's runtime package list is enough to serve (requirements-runtime.txt).

The image leaves out packages that serving never imports (boosted-tree libraries, plotting,
download clients). A subprocess blocks them, then serves a combined prediction with
explanations, the model list, an XLSX template and a CSV batch job through the real app on the
committed fixture models. If serving ever needs a left-out package, this fails in CI instead of
in the deployment.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = ("xgboost", "lightgbm", "catboost", "plotly", "kaleido", "ucimlrepo", "requests")

SCRIPT = r"""
import importlib.abc, sys, tempfile, time
from pathlib import Path

BLOCKED = set(sys.argv[1].split(","))

class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(f"{name} is not in requirements-runtime.txt")
        return None

sys.meta_path.insert(0, Block())

from fastapi.testclient import TestClient
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.schemas import examples as ex
from backend.app.services.templates import flatten_combined
from tests.fixture_models import fixture_paths
import pandas as pd

root = Path.cwd()
tmp = Path(tempfile.mkdtemp())
settings = Settings(
    database_url=f"sqlite:///{(tmp / 'api.db').as_posix()}", database_url_direct=None,
    project_root=root, job_executor="thread", job_workers=1, jobs_dir=tmp / "jobs",
    rate_limit_enabled=False, api_key=None,
)
with TestClient(create_app(settings, module_paths=fixture_paths())) as c:
    assert c.get("/api/v1/ready").json()["ready"] is True
    r = c.post("/api/v1/predict/combined", json=ex.COMBINED, params={"explain": "true"})
    assert r.status_code == 200, r.text[:300]
    mods = r.json()["modules"]
    assert mods["complications"]["status"] == "ok"
    assert c.get("/api/v1/models").status_code == 200
    x = c.get("/api/v1/templates/combined.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    csv = pd.DataFrame([flatten_combined(ex.COMBINED)]).to_csv(index=False).encode()
    job = c.post("/api/v1/batch/combined", files={"file": ("one.csv", csv, "text/csv")},
                 params={"explain": "all"}).json()
    for _ in range(200):
        state = c.get(f"/api/v1/batch/jobs/{job['job_id']}").json()
        if state["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert state["status"] == "done", state
    xlsx = c.get(f"/api/v1/batch/jobs/{job['job_id']}/results", params={"format": "xlsx"})
    assert xlsx.status_code == 200
loaded = sorted(m for m in sys.modules if m.split(".")[0] in BLOCKED)
assert not loaded, loaded
print("served without", ",".join(sorted(BLOCKED)))
"""


def test_serving_needs_no_excluded_package() -> None:
    r = subprocess.run(
        [sys.executable, "-c", SCRIPT, ",".join(EXCLUDED)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        env={**_env(), "DATABASE_URL": "sqlite://", "DATABASE_URL_DIRECT": ""},
    )
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-4000:])
    assert "served without" in r.stdout


def test_runtime_list_is_pinned_by_the_lock() -> None:
    """Every runtime package has a version in requirements-lock.txt (used as constraints)."""
    lock = {
        line.split("==")[0].lower().replace("_", "-")
        for line in (ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines()
        if "==" in line and not line.startswith("#")
    }
    runtime = [
        line.split("[")[0].strip().lower()
        for line in (ROOT / "requirements-runtime.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    missing = [p for p in runtime if p.replace("_", "-") not in lock]
    assert not missing, missing
    assert not set(EXCLUDED) & set(runtime)


def _env() -> dict[str, str]:
    import os

    return {k: v for k, v in os.environ.items() if not k.startswith(("DATABASE_URL", "PYTEST"))}
