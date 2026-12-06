"""The models bundle: deterministic packaging and a verified install (model_bundle.py)."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from shared.utilities.download import sha256_file
from shared.utilities.model_bundle import (
    BundleError,
    bundle_members,
    install,
    package,
    verify_tree,
)
from tests.fixture_models import FIXTURE_ROOT, MODELS_SUBDIR


@pytest.fixture
def models(tmp_path: Path) -> Path:
    """The fixture models of A, B and C merged into one models/ tree (the real layout)."""
    out = tmp_path / "models"
    for code, sub in MODELS_SUBDIR.items():
        shutil.copytree(FIXTURE_ROOT / code / sub, out / Path(sub).name)
    return out


def _committed_only(models: Path, dest: Path) -> Path:
    """What the image holds before the fetch: the committed JSON files, no binaries."""
    for p in models.rglob("*.json"):
        target = dest / p.relative_to(models)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, target)
    return dest


def _rewrite(zip_path: Path, out: Path, change: dict[str, bytes | None]) -> Path:
    """Copy a zip, replacing (bytes) or dropping (None) entries; new names are added."""
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            if info.filename in change:
                data = change.pop(info.filename)
                if data is not None:
                    dst.writestr(info, data)
            else:
                dst.writestr(info, src.read(info.filename))
        for name, data in change.items():
            if data is not None:
                dst.writestr(name, data)
    return out


def test_fixture_tree_verifies(models: Path) -> None:
    assert verify_tree(models) == []


def test_package_is_deterministic(models: Path, tmp_path: Path) -> None:
    a = package(models, tmp_path / "a" / "m.zip", "v0")
    b = package(models, tmp_path / "b" / "m.zip", "v0")
    assert a.sha256 == b.sha256 == sha256_file(a.zip_path)
    assert a.files == len(bundle_members(models))


def test_install_round_trip(models: Path, tmp_path: Path) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    dest = _committed_only(models, tmp_path / "dest")
    assert verify_tree(dest)  # binaries missing before the install
    installed = install(bundle.zip_path, bundle.sha256, dest)
    assert verify_tree(dest) == []
    assert {Path(n).name for n in installed} >= {"model.joblib", "xai_background.parquet"}
    for name in installed:
        assert sha256_file(dest / name) == sha256_file(models / name) or name.endswith(".json")


def test_wrong_pinned_hash_is_refused_and_nothing_installed(models: Path, tmp_path: Path) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    dest = _committed_only(models, tmp_path / "dest")
    with pytest.raises(BundleError, match="pinned"):
        install(bundle.zip_path, "0" * 64, dest)
    assert not list(dest.rglob("*.joblib"))


def test_tampered_entry_is_refused(models: Path, tmp_path: Path) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    name = next(n for n in zipfile.ZipFile(bundle.zip_path).namelist() if n.endswith(".joblib"))
    bad = _rewrite(bundle.zip_path, tmp_path / "bad.zip", {name: b"not a model"})
    dest = _committed_only(models, tmp_path / "dest")
    with pytest.raises(BundleError, match="manifest"):
        install(bad, sha256_file(bad), dest)
    assert not list(dest.rglob("*.joblib"))


@pytest.mark.parametrize("extra", ["../escape.joblib", "module_a/x/notes.txt"])
def test_unlisted_or_unsafe_entries_are_refused(models: Path, tmp_path: Path, extra: str) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    bad = _rewrite(bundle.zip_path, tmp_path / "bad.zip", {extra: b"x"})
    with pytest.raises(BundleError, match="manifest"):
        install(bad, sha256_file(bad), tmp_path / "dest")
    assert not (tmp_path / "escape.joblib").exists()


def test_unsafe_name_listed_in_manifest_is_refused(models: Path, tmp_path: Path) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    with zipfile.ZipFile(bundle.zip_path) as zf:
        manifest = json.loads(zf.read("MANIFEST.json"))
    manifest["files"]["../escape.joblib"] = {"sha256": "0" * 64, "bytes": 1}
    bad = _rewrite(
        bundle.zip_path,
        tmp_path / "bad.zip",
        {"MANIFEST.json": json.dumps(manifest).encode(), "../escape.joblib": b"x"},
    )
    with pytest.raises(BundleError, match="unexpected bundle entry"):
        install(bad, sha256_file(bad), tmp_path / "dest")
    assert not (tmp_path / "escape.joblib").exists()


def test_bundle_must_match_committed_metadata(models: Path, tmp_path: Path) -> None:
    bundle = package(models, tmp_path / "m.zip", "v0")
    dest = _committed_only(models, tmp_path / "dest")
    meta = next(dest.rglob("metadata.json"))
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["note"] = "committed metadata changed after the bundle was built"
    meta.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(BundleError, match="differs from the committed file"):
        install(bundle.zip_path, bundle.sha256, dest)


def test_crlf_committed_metadata_still_matches(models: Path, tmp_path: Path) -> None:
    """A Windows checkout (CRLF) of the same metadata is the same file."""
    bundle = package(models, tmp_path / "m.zip", "v0")
    dest = _committed_only(models, tmp_path / "dest")
    for p in dest.rglob("*.json"):
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    install(bundle.zip_path, bundle.sha256, dest)
    assert verify_tree(dest) == []


def test_inconsistent_models_are_not_packaged(models: Path, tmp_path: Path) -> None:
    next(models.rglob("model.joblib")).write_bytes(b"changed")
    with pytest.raises(BundleError, match="refusing to package"):
        package(models, tmp_path / "m.zip", "v0")


def test_verify_tree_reports_missing_background_cache(models: Path) -> None:
    next(models.rglob("xai_background.parquet")).unlink()
    problems = verify_tree(models)
    assert len(problems) == 1 and "xai_background.parquet missing" in problems[0]
