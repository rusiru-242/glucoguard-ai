"""Phase 10: export the build-time data the frontend reads (nothing here is hand-written).

    python scripts/export_frontend_meta.py

Writes, under frontend/:

- ``openapi.json`` - the backend OpenAPI document (``npm run gen:api`` turns it into
  TypeScript types; the form reads labels, units and ranges from it);
- ``src/generated/data_dictionary.json`` - the upload-template data dictionary per module
  (type, unit, allowed values, range, which module needs the field), built by the same backend
  function as the xlsx template's ``data_dictionary`` sheet;
- ``src/generated/feature_display.json`` - configs/feature_display.yaml as JSON;
- ``src/generated/form_meta.json`` - the form layout (configs/form_layout.yaml), the Module C
  drug list, the derivation parameters and expected derived values computed by the predictors'
  code (backend/app/services/form_fields.py; needs the models);
- ``src/generated/model_cards.json`` - the Phase 07 model cards (markdown), which the API does
  not serve;
- ``src/test/fixtures/models.json`` - the ``GET /models`` response, for the test mocks only (the
  other mocks read backend/app/schemas/example_responses/ and reports/ directly).

The schema is built without starting the app (no database is opened). The data dictionary needs
the model metadata, so the models must be present; nothing is predicted. Re-run after any
backend schema, model or display-config change.

    python scripts/export_frontend_meta.py --check

writes nothing and exits 1 if any committed file differs from what would be written (Phase 11
contract check). Without the real models (fresh clone, CI) only the model-independent files
(openapi.json, feature_display.json, model_cards.json) are checked; the rest is reported as
skipped.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import math  # noqa: E402
from typing import Any  # noqa: E402

import yaml  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas.models import ModelList  # noqa: E402
from backend.app.services.disclaimer import DISCLAIMER  # noqa: E402
from backend.app.services.form_fields import form_meta  # noqa: E402
from backend.app.services.registry import ModelRegistry, RegistryError  # noqa: E402
from backend.app.services.templates import MODULES, dictionary  # noqa: E402
from shared.utilities.download import sha256_text  # noqa: E402

FRONTEND = ROOT / "frontend"
GENERATED = FRONTEND / "src" / "generated"
DISPLAY = ROOT / "configs" / "feature_display.yaml"
CARDS = ROOT / "reports" / "evaluation" / "model_cards"


def _clean(v: Any) -> Any:
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def _render(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _registry(required: bool) -> ModelRegistry | None:
    """The real models' registry (metadata only; no explainers), or None if they are absent."""
    try:
        return ModelRegistry.load(ROOT, check_backgrounds=False)
    except RegistryError as exc:
        if required or not isinstance(exc.__cause__, FileNotFoundError):
            raise
        return None


def build(reg: ModelRegistry | None) -> dict[Path, Any]:
    """Every output file and its content; model-dependent files only when ``reg`` is given."""
    out: dict[Path, Any] = {}
    settings = Settings(database_url="sqlite://", database_url_direct=None, project_root=ROOT)
    out[FRONTEND / "openapi.json"] = create_app(settings).openapi()

    if reg is not None:
        dd = {
            m: [
                {k: _clean(v) for k, v in row.items()}
                for row in dictionary(m, reg).to_dict("records")
            ]
            for m in MODULES
        }
        out[GENERATED / "data_dictionary.json"] = {"generated_by": Path(__file__).name, **dd}
        models = ModelList(disclaimer=DISCLAIMER, models=reg.describe()).model_dump(mode="json")
        out[FRONTEND / "src" / "test" / "fixtures" / "models.json"] = models
        out[GENERATED / "form_meta.json"] = {"generated_by": Path(__file__).name, **form_meta(ROOT)}

    display = yaml.safe_load(DISPLAY.read_text(encoding="utf-8"))
    out[GENERATED / "feature_display.json"] = {
        "generated_by": Path(__file__).name,
        "source": "configs/feature_display.yaml",
        "source_sha256": sha256_text(DISPLAY),  # LF-normalised: same on every OS
        **display,
    }
    cards = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CARDS.glob("*.md"))}
    out[GENERATED / "model_cards.json"] = {
        "generated_by": Path(__file__).name,
        "source": "reports/evaluation/model_cards/",
        "cards": cards,
    }
    return out


def check() -> int:
    """0 if every committed file equals its regenerated content; 1 (and the list) otherwise."""
    reg = _registry(required=False)
    stale = []
    for path, data in build(reg).items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        # compare parsed JSON so a CRLF checkout does not count as a difference
        if current is None or json.loads(current) != json.loads(_render(data)):
            stale.append(path.relative_to(ROOT).as_posix())
    if reg is None:
        print(
            "real models absent: data_dictionary.json, form_meta.json and fixtures/models.json"
            " not checked"
        )
    if stale:
        print("out of date (run python scripts/export_frontend_meta.py):")
        for p in stale:
            print(f"  {p}")
        return 1
    print("frontend metadata is up to date")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--check" in args:
        return check()
    for path, data in build(_registry(required=True)).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_render(data), encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
