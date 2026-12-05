"""Download NHANES public-use Linked Mortality Files and the R read-in program.

Reads configs/datasets.yaml. Use --dry-run to preview and --force to re-download.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

from shared.data_acquisition import linked_mortality  # noqa: E402
from shared.data_acquisition.cli import run_single  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_single(linked_mortality.run, __doc__.splitlines()[0]))
