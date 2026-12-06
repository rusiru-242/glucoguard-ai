"""Download, verify and install the trained models before the API starts (Phase 12).

    python scripts/fetch_models.py                 # what the container runs at start
    python scripts/fetch_models.py --url file:///path/to/glucoguard-models-v1.0.0.zip

1. If every model in ``models/`` is present and passes its checks (model hash = metadata, SHAP
   background = metadata, model and parquet), nothing is downloaded.
2. Otherwise the bundle is downloaded from ``MODELS_RELEASE_URL`` (or ``--url``), else from
   ``url`` in configs/release.yaml (the GitHub release asset). http(s) and file URLs work.
3. The zip's SHA-256 must equal ``sha256`` in configs/release.yaml (it cannot be overridden),
   its contents must match its manifest, its JSON files must equal the committed ones, and every
   model must match its metadata (shared/utilities/model_bundle.py). Only then is it installed.

Exit 0 when the models are installed and verified, 1 on any failure: the container then stops
instead of serving unverified models. Only the URL's scheme and host are printed (a mirror URL
may carry a token).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import urllib.request  # noqa: E402
from urllib.parse import urlsplit  # noqa: E402

import yaml  # noqa: E402

from shared.utilities.model_bundle import BundleError, install, verify_tree  # noqa: E402

RELEASE = ROOT / "configs" / "release.yaml"
MAX_BYTES = 512 * 1024 * 1024
TIMEOUT_S = 60
ATTEMPTS = 3


def where(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}" if parts.scheme != "file" else "file://"


def download(url: str, target: Path) -> int:
    """Stream ``url`` to ``target``; retried, size-capped. Returns the byte count."""
    if urlsplit(url).scheme not in ("https", "http", "file"):
        raise ValueError("MODELS_RELEASE_URL must be an https, http or file URL")
    last: Exception | None = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "glucoguard-fetch-models"})
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r, target.open("wb") as out:
                total = 0
                while chunk := r.read(1 << 20):
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise ValueError("download exceeds the size limit")
                    out.write(chunk)
            return total
        except (OSError, ValueError) as exc:
            last = exc
            if isinstance(exc, ValueError) or attempt == ATTEMPTS:
                break
            time.sleep(2**attempt)
    raise RuntimeError(f"download failed ({type(last).__name__}: {last})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dest", type=Path, default=ROOT / "models")
    ap.add_argument("--url", default=None, help="default: MODELS_RELEASE_URL, else release.yaml")
    args = ap.parse_args(argv)
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))["models"]
    dest = args.dest.resolve()

    if not verify_tree(dest):
        print(f"models present and verified ({release['version']}); nothing to download")
        return 0
    url = args.url or os.environ.get("MODELS_RELEASE_URL") or release["url"]
    print(f"fetching models {release['version']} from {where(url)}", flush=True)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="glucoguard_fetch_", ignore_cleanup_errors=True) as tmp:
        zip_path = Path(tmp) / release["file"]
        try:
            size = download(url, zip_path)
            installed = install(zip_path, release["sha256"], dest)
        except (BundleError, RuntimeError, ValueError) as exc:
            print(f"ERROR: models not installed: {exc}", file=sys.stderr)
            return 1
    print(
        f"installed {len(installed)} files ({size / 1e6:.1f} MB) in "
        f"{time.monotonic() - start:.1f} s; every hash verified"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
