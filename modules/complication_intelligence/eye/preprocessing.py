"""Module B – eye complication dataset (configs/module_b.yaml -> complications.eye)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from modules.complication_intelligence.common import ComplicationResult, build_complication

NAME = "eye"


def build(nhanes: pd.DataFrame, cfg: dict[str, Any], root: Path) -> ComplicationResult:
    return build_complication(NAME, nhanes, cfg, root)
