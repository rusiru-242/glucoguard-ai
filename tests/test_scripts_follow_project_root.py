"""Scripts that rebuild data, models or reports must read and write under GLUCOGUARD_ROOT.

documentation/reproduce.md and scripts/verify_reproducibility.py run them in a scratch copy with
GLUCOGUARD_ROOT set; a script that builds paths from its own location (``ROOT``) would read the
checkout's data and overwrite its committed models and reports instead.
"""

import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# the rebuild sequence of documentation/reproduce.md
REBUILD = [
    "build_datasets.py",
    "train_module_a.py",
    "train_module_b.py",
    "train_module_b_variants.py",
    "train_module_c.py",
    "risk_tiers_module_c.py",
    "explain_models.py",
]


@pytest.mark.parametrize("name", REBUILD)
def test_rebuild_script_uses_project_root_only_for_imports(name: str) -> None:
    source = (SCRIPTS / name).read_text(encoding="utf-8")
    uses = [
        line.strip()
        for line in source.splitlines()
        if re.search(r"\bROOT\b", line) and "sys.path" not in line
    ]
    # the only allowed use is the definition that makes `python scripts/<name>.py` importable
    assert uses in ([], ["ROOT = Path(__file__).resolve().parents[1]"]), uses
