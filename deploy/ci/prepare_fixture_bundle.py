"""Prepare the CI container test: a model bundle built from the committed synthetic fixture models.

    python deploy/ci/prepare_fixture_bundle.py      # writes ci-build/ and dist/ (git-ignored)

The real models are not on GitHub runners, so the CI container job (.github/workflows/ci.yml)
runs the image with the fixture models instead, through the same download-and-verify path:

- ``dist/glucoguard-models-ci.zip``: the fixture models packaged by scripts/package_models.py
  code (shared/utilities/model_bundle.py), served to the container as ``file:///bundle/...``;
- ``ci-build/release.yaml``: pins that zip's SHA-256 (mounted over configs/release.yaml);
- ``ci-build/models/``: the fixtures' metadata.json and xai_background.json only (mounted over
  models/, as the image's committed JSON files are for the real models).

Their numbers mean nothing (tests/fixture_models.py). Research prototype - not for clinical
diagnosis.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from shared.utilities.model_bundle import package  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "models"
BUILD = ROOT / "ci-build"
DIST = ROOT / "dist"
ZIP_NAME = "glucoguard-models-ci.zip"
VERSION = "ci-fixtures"
JSON_FILES = ("metadata.json", "xai_background.json")


def main() -> int:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    full = BUILD / "models-full"
    for module in ("A", "B", "C"):
        shutil.copytree(FIXTURES / module / "models", full, dirs_exist_ok=True)

    DIST.mkdir(exist_ok=True)
    result = package(full, DIST / ZIP_NAME, VERSION)

    overlay = BUILD / "models"
    for meta in full.rglob("metadata.json"):
        d = meta.parent
        target = overlay / d.relative_to(full)
        target.mkdir(parents=True, exist_ok=True)
        for name in JSON_FILES:
            if (d / name).is_file():
                shutil.copyfile(d / name, target / name)
    # the container runs as uid 1000, the runner as another uid: fetch_models.py writes here
    for p in [overlay, *overlay.rglob("*")]:
        p.chmod(0o777 if p.is_dir() else 0o666)

    release = {
        "models": {
            "version": VERSION,
            "file": ZIP_NAME,
            "url": f"file:///bundle/{ZIP_NAME}",
            "sha256": result.sha256,
        }
    }
    (BUILD / "release.yaml").write_text(yaml.safe_dump(release, sort_keys=False), "utf-8")
    print(f"{ZIP_NAME}: {result.files} files, sha256 {result.sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
