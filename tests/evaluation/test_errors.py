"""FP / FN profiles."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from shared.evaluation.errors import cells, error_profile


def test_cells_cover_the_confusion_matrix() -> None:
    y = np.array([1, 1, 0, 0])
    p = np.array([0.9, 0.1, 0.8, 0.2])
    assert list(cells(y, p, 0.5)) == ["tp", "fn", "fp", "tn"]


def test_error_profile_describes_each_cell() -> None:
    frame = pd.DataFrame({"age": [70, 30, 60, 20, 65], "sex": ["f", "m", "f", "m", None]})
    y = np.array([1, 1, 0, 0, 1])
    p = np.array([0.9, 0.1, 0.8, 0.2, 0.7])
    prof = error_profile(frame, y, p, 0.5, ["age"], ["sex"])
    assert prof["cells"]["tp"]["n"] == 2 and prof["cells"]["fn"]["n"] == 1
    assert prof["cells"]["tp"]["numeric_mean"]["age"] == pytest.approx(67.5)
    assert prof["cells"]["tp"]["categorical_share"]["sex"] == {"f": 0.5, "Missing": 0.5}
    assert prof["cells"]["fp"]["mean_predicted"] == pytest.approx(0.8)
    assert sum(c["n"] for c in prof["cells"].values()) == len(y)
