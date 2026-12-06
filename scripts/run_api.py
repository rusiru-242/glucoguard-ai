"""Run the GlucoGuard AI API with uvicorn (research prototype - not for clinical diagnosis).

    python scripts/run_api.py                 # dev: 127.0.0.1:8000, auto-reload
    python scripts/run_api.py --no-reload     # as in deployment
    python scripts/run_api.py --port 8080

Host and port default to API_HOST / API_PORT (.env). Docs: http://<host>:<port>/api/v1/docs
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import os  # noqa: E402

import uvicorn  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default=os.environ.get("API_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("API_PORT", "8000")))
    ap.add_argument("--no-reload", action="store_true", help="disable auto-reload")
    args = ap.parse_args()
    dev = os.environ.get("GLUCOGUARD_ENV", "development") == "development"
    uvicorn.run(
        "backend.app.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=dev and not args.no_reload,
        reload_dirs=[str(ROOT / "backend")] if dev and not args.no_reload else None,
        app_dir=str(ROOT),
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
