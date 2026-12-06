"""Write the integration golden files tests/integration/golden/module_{a,b,c}.json (Phase 11).

    python scripts/generate_golden.py

50 fixed VALIDATION rows per module (seed 42) go through the real API in-process (SQLite, no
network); each file stores the split's SHA-256, the model versions, the row positions and the
projected outputs (status, probability, category, flags, top-3 factors). No patient inputs are
stored. Models, thresholds and evaluation are final, so these files should never need to change;
regenerate only after a deliberate, logged model change, and review the diff.
"""

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from tests.integration.inputs import (  # noqa: E402
    ENDPOINTS,
    GOLDEN_DIR,
    inputs,
    project,
    sha256,
)


def main() -> int:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp, 'golden.db').as_posix()}",
            database_url_direct=None,
            api_key=None,
            job_executor="thread",
            jobs_dir=Path(tmp) / "jobs",
            rate_limit_enabled=False,
            project_root=ROOT,
        )
        with TestClient(create_app(settings)) as client:
            versions = client.get("/api/v1/models").json()
            for code, endpoint in ENDPOINTS.items():
                pos, recs, path = inputs(code)
                rows: list[dict[str, Any]] = []
                for p, rec in zip(pos, recs, strict=True):
                    r = client.post(f"/api/v1/predict/{endpoint}", json=rec)
                    r.raise_for_status()
                    rows.append({"position": p, "output": project(r.json())})
                doc = {
                    "module": code,
                    "endpoint": f"/api/v1/predict/{endpoint}",
                    "split": path.relative_to(ROOT).as_posix(),
                    "split_sha256": sha256(path),
                    "model_versions": {
                        m["id"]: m["version"]
                        for m in versions["models"]
                        if m["id"].startswith(f"module_{code.lower()}.")
                    },
                    "rows": rows,
                }
                out = GOLDEN_DIR / f"module_{code.lower()}.json"
                out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
                statuses: dict[str, int] = {}
                for row in rows:
                    s = row["output"]["status"]
                    statuses[s] = statuses.get(s, 0) + 1
                print(f"{out.relative_to(ROOT)}: {len(rows)} rows {statuses}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
