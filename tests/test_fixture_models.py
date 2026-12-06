"""The committed synthetic fixture models stay small, complete and hash-consistent."""

from __future__ import annotations

import json

from shared.utilities.download import sha256_file, sha256_text
from tests.fixture_models import FIXTURE_ROOT, fixture_paths

MAX_BYTES = 1024 * 1024  # fixtures must stay under 1 MiB in total


def test_fixture_models_are_small() -> None:
    total = sum(p.stat().st_size for p in FIXTURE_ROOT.rglob("*") if p.is_file())
    assert 0 < total < MAX_BYTES, f"fixture models are {total} bytes"


def test_fixture_model_files_match_their_metadata() -> None:
    metas = list(FIXTURE_ROOT.rglob("metadata.json"))
    assert len(metas) >= 9  # A: 2, B: 4 + kidney_full + survival, C: 1
    for meta_path in metas:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        model = meta_path.parent / "model.joblib"
        assert sha256_file(model) == meta["model_sha256"], model


def test_fixture_backgrounds_match_their_metadata() -> None:
    """Background records hash metadata.json as LF text, so they hold on CRLF and LF checkouts."""
    records = list(FIXTURE_ROOT.rglob("xai_background.json"))
    assert len(records) >= 8
    for rec_path in records:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        assert rec["metadata_sha256"] == sha256_text(rec_path.parent / "metadata.json"), rec_path


def test_fixture_metadata_has_no_local_paths() -> None:
    for p in FIXTURE_ROOT.rglob("*.json"):
        text = p.read_text(encoding="utf-8")
        assert ":\\\\" not in text and "/tmp/" not in text and "/Users/" not in text, p


def test_fixture_registry_loads() -> None:
    from backend.app.services.registry import ModelRegistry
    from shared.utilities.paths import get_project_root

    reg = ModelRegistry.load(get_project_root(), fixture_paths())
    assert {m["id"] for m in reg.describe()} >= {"module_a.elevated_risk", "module_c.readmit_30d"}
