"""Download, verify and install the trained models before the API starts (Phase 12).

    python scripts/fetch_models.py                 # what the image build and the container run
    python scripts/fetch_models.py --url file:///path/to/glucoguard-models-v1.0.0.zip

1. If every model in ``models/`` is present and passes its checks (model hash = metadata, SHAP
   background = metadata, model and parquet), nothing is downloaded.
2. Otherwise the bundle is downloaded from ``MODELS_RELEASE_URL`` (or ``--url``), else from
   ``url`` in configs/release.yaml (the GitHub release asset). http(s) and file URLs work.
3. The zip's SHA-256 must equal ``sha256`` in configs/release.yaml (it cannot be overridden),
   its contents must match its manifest, its JSON files must equal the committed ones, and every
   model must match its metadata (shared/utilities/model_bundle.py). Only then is it installed.

Private repository: set ``MODELS_RELEASE_URL`` to the release asset's API URL
(``https://api.github.com/repos/<owner>/<repo>/releases/assets/<id>``) and give a token with read
access to the repository's contents in ``MODELS_RELEASE_TOKEN``, or in a file named by
``MODELS_RELEASE_TOKEN_FILE`` (default ``/run/secrets/MODELS_RELEASE_TOKEN``: a Docker BuildKit
secret, e.g. a Render secret file). The token is sent only to the URL's own host
(``Authorization`` is not forwarded on GitHub's redirect to its download storage) and is never
printed. Public repository: no token needed.

Exit 0 when the models are installed and verified, 1 on any failure: the image build or the
container then stops instead of serving unverified models. Only the URL's scheme and host are
printed (a mirror URL may carry a token).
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
TOKEN_FILE = "/run/secrets/MODELS_RELEASE_TOKEN"


def release_token() -> str | None:
    """MODELS_RELEASE_TOKEN, else the secret file (MODELS_RELEASE_TOKEN_FILE); None if neither."""
    token = os.environ.get("MODELS_RELEASE_TOKEN", "").strip()
    if token:
        return token
    path = Path(os.environ.get("MODELS_RELEASE_TOKEN_FILE") or TOKEN_FILE)
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return token or None


def make_request(url: str, token: str | None) -> urllib.request.Request:
    req = urllib.request.Request(url, headers={"User-Agent": "glucoguard-fetch-models"})
    if token and urlsplit(url).scheme == "https":
        # not forwarded on redirects: GitHub sends asset downloads on to signed storage URLs,
        # which reject (and must never see) the token
        req.add_unredirected_header("Authorization", f"Bearer {token}")
        if urlsplit(url).hostname == "api.github.com":
            req.add_header("Accept", "application/octet-stream")
    return req


def where(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}" if parts.scheme != "file" else "file://"


def download(url: str, target: Path, token: str | None = None) -> int:
    """Stream ``url`` to ``target``; retried, size-capped. Returns the byte count."""
    if urlsplit(url).scheme not in ("https", "http", "file"):
        raise ValueError("MODELS_RELEASE_URL must be an https, http or file URL")
    last: Exception | None = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            req = make_request(url, token)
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
    # the message never includes the token (urllib errors carry the status and reason only)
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
    token = release_token()
    auth = " with a token" if token else ""
    print(f"fetching models {release['version']} from {where(url)}{auth}", flush=True)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="glucoguard_fetch_", ignore_cleanup_errors=True) as tmp:
        zip_path = Path(tmp) / release["file"]
        try:
            size = download(url, zip_path, token)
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
