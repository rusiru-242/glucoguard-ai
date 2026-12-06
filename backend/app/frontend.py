"""Serve the built React app from the API process (Phase 12, same-origin deployment).

Enabled by ``FRONTEND_DIST`` (the ``frontend/dist`` folder written by ``npm run build``). The
API keeps every path under ``/api/v1``; every other GET is the app:

- a file that exists in the build (``/assets/*``, ``/favicon.svg``) is sent as it is, with
  long-lived caching for the content-hashed ``/assets/*`` files;
- any other path is a client-side route and gets ``index.html`` (SPA fallback), never cached;
- an unknown path under ``/api/v1`` stays a JSON 404, and a missing file with an extension the
  build emits (``.js``, ``.css``, ...) is a 404 too, so a broken asset link fails visibly
  (client routes may contain dots, e.g. model ids such as ``module_a.elevated_risk``).

The pages get the frontend Content-Security-Policy (``FRONTEND_CSP`` in backend/app/security.py,
the header form of frontend/csp.ts for a same-origin build).
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse

from backend.app.config import API_PREFIX
from backend.app.errors import problem

# With X-Content-Type-Options: nosniff a wrong type breaks the app; slim images may lack
# /etc/mime.types, so the types the build emits are registered explicitly.
STATIC_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".map": "application/json",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
    ".txt": "text/plain",
}
for _ext, _type in STATIC_TYPES.items():
    mimetypes.add_type(_type, _ext)

IMMUTABLE = "public, max-age=31536000, immutable"
API_ROOT = API_PREFIX.strip("/")


class FrontendNotBuiltError(RuntimeError):
    """FRONTEND_DIST is set but holds no index.html."""


def mount_frontend(app: FastAPI, dist: Path) -> None:
    """Add the catch-all route. Call after every API router is included."""
    dist = dist.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise FrontendNotBuiltError(f"{index} not found; run `npm run build` in frontend/")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> Any:
        if path == API_ROOT or path.startswith(API_ROOT + "/"):
            return problem(404, "Not found", "No such API route.")
        if path:
            candidate = (dist / path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist):
                cache = IMMUTABLE if path.startswith("assets/") else "no-cache"
                return FileResponse(candidate, headers={"Cache-Control": cache})
            if Path(path).suffix.lower() in STATIC_TYPES:
                return problem(404, "Not found", "No such file.")
        return FileResponse(index, headers={"Cache-Control": "no-store"})


__all__ = ["FrontendNotBuiltError", "mount_frontend"]
