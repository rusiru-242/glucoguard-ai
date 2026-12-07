"""Write configs/required_fields.yaml: every served model feature -> the inputs that feed it.

    python scripts/build_required_fields.py           # write
    python scripts/build_required_fields.py --check   # exit 1 if the committed file is stale

Reads only committed files (models/*/metadata.json, configs/form_layout.yaml and the
predictor schemas), so CI runs the check without the model binaries.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

from backend.app.services.required_fields import CONFIG, build, render  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = get_project_root()
    text = render(build(root))
    path = root / CONFIG
    if "--check" in args:
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current.replace("\r\n", "\n") != text:
            print(
                f"{CONFIG.as_posix()} is out of date (run python scripts/build_required_fields.py)"
            )
            return 1
        print(f"{CONFIG.as_posix()} is up to date")
        return 0
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {CONFIG.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
