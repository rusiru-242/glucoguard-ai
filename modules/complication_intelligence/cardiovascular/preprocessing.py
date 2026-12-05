"""Module B – cardiovascular datasets: cross-sectional CVD and CV-death survival."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from modules.complication_intelligence.common import ComplicationResult, build_complication


def build(nhanes: pd.DataFrame, cfg: dict[str, Any], root: Path) -> ComplicationResult:
    """Self-reported CVD (MCQ160B-F) — cross-sectional."""
    return build_complication("cardiovascular", nhanes, cfg, root)


def build_survival(
    nhanes: pd.DataFrame, lmf: pd.DataFrame, cfg: dict[str, Any], root: Path
) -> ComplicationResult:
    """CV death (LMF UCOD_LEADING heart or cerebrovascular) with months of follow-up."""
    return build_complication("cardiovascular_survival", nhanes, cfg, root, lmf=lmf)
