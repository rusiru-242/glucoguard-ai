"""Rebuild the committed synthetic fixture models in tests/fixtures/models/ (Phase 11).

    python scripts/build_test_fixtures.py

Trains tiny A, B and C models on synthetic data with the real pipeline code (see
tests/fixture_models.py). Re-run after a change to the training, metadata or explanation code,
then commit the result. Never touches models/ or datasets/.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.fixture_models import FIXTURE_ROOT, build  # noqa: E402


def main() -> int:
    build(FIXTURE_ROOT)
    files = [p for p in FIXTURE_ROOT.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    print(f"wrote {len(files)} files, {total / 1024:.0f} KiB, to {FIXTURE_ROOT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
