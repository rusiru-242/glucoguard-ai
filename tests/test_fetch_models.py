"""scripts/fetch_models.py: the container's start-up model fetch (file URLs, no network)."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from shared.utilities.model_bundle import package, verify_tree
from tests.fixture_models import FIXTURE_ROOT, MODELS_SUBDIR

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("fetch_models", ROOT / "scripts" / "fetch_models.py")
assert _spec and _spec.loader
fm = importlib.util.module_from_spec(_spec)
sys.modules["fetch_models"] = fm
_spec.loader.exec_module(fm)


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A bundle of the fixture models, a release.yaml pinning it, and an image-like models/."""
    models = tmp_path / "src"
    for code, sub in MODELS_SUBDIR.items():
        shutil.copytree(FIXTURE_ROOT / code / sub, models / Path(sub).name)
    bundle = package(models, tmp_path / "dist" / "m.zip", "v0")
    release = tmp_path / "release.yaml"
    release.write_text(
        yaml.safe_dump(
            {
                "models": {
                    "version": "v0",
                    "file": "m.zip",
                    "url": bundle.zip_path.as_uri(),
                    "sha256": bundle.sha256,
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fm, "RELEASE", release)
    monkeypatch.delenv("MODELS_RELEASE_URL", raising=False)
    dest = tmp_path / "models"
    for p in models.rglob("*.json"):  # committed metadata only, as in the image
        (dest / p.relative_to(models)).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest / p.relative_to(models))
    return bundle.zip_path, dest


def test_fetch_installs_and_verifies(setup: tuple[Path, Path], capsys) -> None:
    _, dest = setup
    assert fm.main(["--dest", str(dest)]) == 0
    assert verify_tree(dest) == []
    assert "every hash verified" in capsys.readouterr().out
    # second start: nothing to download
    assert fm.main(["--dest", str(dest)]) == 0
    assert "nothing to download" in capsys.readouterr().out


def test_env_url_overrides_release_url(
    setup: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    zip_path, dest = setup
    mirror = tmp_path / "mirror" / "copy.zip"
    mirror.parent.mkdir()
    shutil.copyfile(zip_path, mirror)
    zip_path.unlink()  # the release.yaml URL no longer works
    monkeypatch.setenv("MODELS_RELEASE_URL", mirror.as_uri())
    assert fm.main(["--dest", str(dest)]) == 0


def test_a_different_bundle_is_refused(setup: tuple[Path, Path], capsys) -> None:
    zip_path, dest = setup
    zip_path.write_bytes(zip_path.read_bytes() + b"\0")  # not the pinned bundle any more
    assert fm.main(["--dest", str(dest)]) == 1
    assert "pinned" in capsys.readouterr().err
    assert not list(dest.rglob("*.joblib"))


def test_only_http_and_file_urls(setup: tuple[Path, Path], capsys) -> None:
    _, dest = setup
    assert fm.main(["--dest", str(dest), "--url", "ftp://example.org/m.zip"]) == 1
    assert "https, http or file" in capsys.readouterr().err


def test_printed_location_hides_path_and_query() -> None:
    assert fm.where("https://host.example/a/b.zip?token=secret") == "https://host.example"


# ------------------------------------------------------------------ private release token
def test_token_from_env_or_secret_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "MODELS_RELEASE_TOKEN"
    monkeypatch.delenv("MODELS_RELEASE_TOKEN", raising=False)
    monkeypatch.setenv("MODELS_RELEASE_TOKEN_FILE", str(secret))
    assert fm.release_token() is None  # no file: a public release
    secret.write_text("  file-token\n", encoding="utf-8")
    assert fm.release_token() == "file-token"
    monkeypatch.setenv("MODELS_RELEASE_TOKEN", "env-token")
    assert fm.release_token() == "env-token"


def test_token_is_sent_to_the_asset_host_only() -> None:
    url = "https://api.github.com/repos/o/r/releases/assets/1"
    req = fm.make_request(url, "secret-token")
    # unredirected: urllib does not copy it onto GitHub's redirect to signed storage
    assert req.unredirected_hdrs["Authorization"] == "Bearer secret-token"
    assert "Authorization" not in req.headers
    assert req.headers["Accept"] == "application/octet-stream"
    plain = fm.make_request("https://github.com/o/r/releases/download/v1/m.zip", "t")
    assert "Accept" not in plain.headers
    assert not fm.make_request("http://mirror.example/m.zip", "t").unredirected_hdrs
    assert not fm.make_request(url, None).unredirected_hdrs


def test_token_is_never_printed(
    setup: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setenv("MODELS_RELEASE_TOKEN", "do-not-print-me")
    _, dest = setup
    assert fm.main(["--dest", str(dest)]) == 0
    out = capsys.readouterr()
    assert "with a token" in out.out
    assert "do-not-print-me" not in out.out + out.err
