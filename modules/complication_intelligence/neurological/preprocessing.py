"""Module B – peripheral neuropathy dataset (NHANES 1999-2004, LEXPN monofilament)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from modules.complication_intelligence.common import ComplicationResult, build_complication

NAME = "neuropathy"


def build(nhanes_1999_2004: pd.DataFrame, cfg: dict[str, Any], root: Path) -> ComplicationResult:
    return build_complication(NAME, nhanes_1999_2004, cfg, root)
