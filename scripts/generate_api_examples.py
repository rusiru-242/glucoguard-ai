"""Phase 09: generate the OpenAPI response examples from the real models.

    python scripts/generate_api_examples.py

Posts the fictional request examples in backend/app/schemas/examples.py to the in-process API
(TestClient, real models, temporary SQLite database) and writes each response to
backend/app/schemas/example_responses/<name>.json. Response examples are therefore always real
model output for fictional inputs, never written by hand. Re-run after any model change.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import tempfile  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import API_PREFIX, Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas import examples as ex  # noqa: E402

REQUESTS = {
    "early_detection": ("/predict/early-detection", ex.EARLY_DETECTION),
    "complications": ("/predict/complications", ex.COMPLICATIONS),
    "readmission": ("/predict/readmission", ex.READMISSION),
    "combined": ("/predict/combined", ex.COMBINED),
}


def main() -> None:
    out_dir = ex.EXAMPLES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp, 'examples.db').as_posix()}",
            database_url_direct=None,  # never migrate a .env (e.g. Neon) database
            jobs_dir=Path(tmp, "jobs"),
            auto_migrate=True,
            project_root=ROOT,
            job_executor="thread",
            api_key=None,
        )
        with TestClient(create_app(settings)) as client:
            for name, (path, body) in REQUESTS.items():
                r = client.post(API_PREFIX + path, json=body)
                r.raise_for_status()
                target = out_dir / f"{name}.json"
                target.write_text(
                    json.dumps(r.json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                print(f"wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
