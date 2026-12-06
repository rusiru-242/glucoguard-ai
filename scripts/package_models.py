"""Package the trained models into the release bundle (Phase 12).

    python scripts/package_models.py        # models/ -> dist/glucoguard-models-v1.0.0.zip
    python scripts/package_models.py --models-dir DIR --version v1.0.0 --out dist

Writes ``dist/glucoguard-models-<version>.zip`` (every model folder: model.joblib, metadata.json,
xai_background.json and the cached xai_background.parquet) and ``dist/SHA256SUMS``. Refuses to
package if any model, metadata or background fails its hash checks. The zip is deterministic: the
same models always give the same SHA-256, which must equal ``sha256`` in configs/release.yaml
(``--check-release`` fails otherwise). dist/ is git-ignored; upload both files to the GitHub
release (documentation/deployment.md).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

import yaml  # noqa: E402

from shared.utilities.model_bundle import BundleError, package  # noqa: E402

RELEASE = ROOT / "configs" / "release.yaml"


def main(argv: list[str] | None = None) -> int:
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))["models"]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--models-dir", type=Path, default=ROOT / "models")
    ap.add_argument("--version", default=release["version"])
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument(
        "--check-release",
        action="store_true",
        help="exit 1 unless the zip's SHA-256 equals configs/release.yaml",
    )
    args = ap.parse_args(argv)
    zip_path = args.out / f"glucoguard-models-{args.version}.zip"
    try:
        result = package(args.models_dir.resolve(), zip_path, args.version)
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    sums = args.out / "SHA256SUMS"
    sums.write_text(f"{result.sha256}  {zip_path.name}\n", encoding="utf-8", newline="\n")
    print(f"wrote {zip_path} ({result.files} files, {result.bytes / 1e6:.1f} MB unpacked)")
    print(f"wrote {sums}")
    print(f"sha256 {result.sha256}")
    if args.check_release:
        pinned = release.get("sha256")
        if result.sha256 != pinned:
            print(f"ERROR: configs/release.yaml pins {pinned}", file=sys.stderr)
            return 1
        print("matches configs/release.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
