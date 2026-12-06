"""Phase 10: export the build-time data the frontend reads (nothing here is hand-written).

    python scripts/export_frontend_meta.py

Writes, under frontend/:

- ``openapi.json`` - the backend OpenAPI document (``npm run gen:api`` turns it into
  TypeScript types; the form reads labels, units and ranges from it);
- ``src/generated/data_dictionary.json`` - the upload-template data dictionary per module
  (type, unit, allowed values, range, which module needs the field), built by the same backend
  function as the xlsx template's ``data_dictionary`` sheet;
- ``src/generated/feature_display.json`` - configs/feature_display.yaml as JSON;
- ``src/generated/model_cards.json`` - the Phase 07 model cards (markdown), which the API does
  not serve;
- ``src/test/fixtures/models.json`` - the ``GET /models`` response, for the test mocks only (the
  other mocks read backend/app/schemas/example_responses/ and reports/ directly).

The schema is built without starting the app (no database is opened). The data dictionary needs
the model metadata, so the models must be present; nothing is predicted. Re-run after any
backend schema, model or display-config change.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
from typing import Any  # noqa: E402

import yaml  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas.models import ModelList  # noqa: E402
from backend.app.services.disclaimer import DISCLAIMER  # noqa: E402
from backend.app.services.registry import ModelRegistry  # noqa: E402
from backend.app.services.templates import MODULES, dictionary  # noqa: E402

FRONTEND = ROOT / "frontend"
GENERATED = FRONTEND / "src" / "generated"
DISPLAY = ROOT / "configs" / "feature_display.yaml"
CARDS = ROOT / "reports" / "evaluation" / "model_cards"


def _clean(v: Any) -> Any:
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    settings = Settings(database_url="sqlite://", database_url_direct=None, project_root=ROOT)
    _write(FRONTEND / "openapi.json", create_app(settings).openapi())

    reg = ModelRegistry.load(ROOT, check_backgrounds=False)  # metadata only; no explainers
    dd = {
        m: [{k: _clean(v) for k, v in row.items()} for row in dictionary(m, reg).to_dict("records")]
        for m in MODULES
    }
    _write(GENERATED / "data_dictionary.json", {"generated_by": Path(__file__).name, **dd})

    models = ModelList(disclaimer=DISCLAIMER, models=reg.describe()).model_dump(mode="json")
    _write(FRONTEND / "src" / "test" / "fixtures" / "models.json", models)

    display = yaml.safe_load(DISPLAY.read_text(encoding="utf-8"))
    _write(
        GENERATED / "feature_display.json",
        {
            "generated_by": Path(__file__).name,
            "source": "configs/feature_display.yaml",
            "source_sha256": _sha(DISPLAY),
            **display,
        },
    )

    cards = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CARDS.glob("*.md"))}
    _write(
        GENERATED / "model_cards.json",
        {
            "generated_by": Path(__file__).name,
            "source": "reports/evaluation/model_cards/",
            "cards": cards,
        },
    )


if __name__ == "__main__":
    main()
