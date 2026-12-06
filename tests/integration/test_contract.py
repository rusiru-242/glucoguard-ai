"""Frontend contract: the committed generated files equal what the generators produce now.

- ``frontend/openapi.json`` and the other exported metadata (scripts/export_frontend_meta.py
  --check; without the real models only the model-independent files are compared);
- ``frontend/src/api/schema.d.ts`` equals ``npm run gen:api`` output (needs Node; skipped
  without it). CI runs the same two checks.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"


def test_export_frontend_meta_is_up_to_date() -> None:
    r = subprocess.run(
        [sys.executable, "scripts/export_frontend_meta.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert r.returncode == 0, r.stdout + r.stderr[-2000:]


def test_gen_api_types_are_up_to_date(tmp_path: Path) -> None:
    npx = shutil.which("npx")
    if npx is None or not (FRONTEND / "node_modules" / "openapi-typescript").exists():
        pytest.skip("Node / frontend dependencies not installed")
    out = tmp_path / "schema.d.ts"
    r = subprocess.run(
        [npx, "openapi-typescript", "openapi.json", "-o", str(out)],
        cwd=FRONTEND,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert r.returncode == 0, r.stderr[-2000:]
    committed = (FRONTEND / "src" / "api" / "schema.d.ts").read_text(encoding="utf-8")
    generated = out.read_text(encoding="utf-8")
    assert committed.replace("\r\n", "\n") == generated.replace(
        "\r\n", "\n"
    ), "schema.d.ts is stale: run `npm run gen:api` in frontend/"
