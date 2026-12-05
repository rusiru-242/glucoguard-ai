from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from shared.data_processing.pipelines import MISSING_CATEGORY, fit_transform_splits

CFG = {
    "features": {"numeric": ["age", "bmi"], "categorical": ["sex"]},
    "forbidden": {"columns": ["label"], "patterns": []},
    "preprocessing": {"numeric_impute": "median", "categorical_impute": "constant"},
}


def _frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train = pd.DataFrame(
        {
            "age": [20.0, 40.0, np.nan, 60.0],
            "bmi": [20.0, np.nan, 30.0, 25.0],
            "sex": pd.Series(["m", "f", pd.NA, "f"], dtype="string"),
            "label": [0, 1, 0, 1],
        }
    )
    val = pd.DataFrame(
        {
            "age": [1000.0, np.nan],
            "bmi": [np.nan, 99.0],
            "sex": pd.Series(["unknown_cat", "m"], dtype="string"),
            "label": [1, 0],
        }
    )
    test = pd.DataFrame(
        {"age": [-50.0], "bmi": [5.0], "sex": pd.Series(["f"], dtype="string"), "label": [0]}
    )
    return train, val, test


def test_imputer_statistics_equal_train_medians(tmp_path: Path) -> None:
    train, val, test = _frames()
    pre, out = fit_transform_splits(
        CFG, train, {"val": val, "test": test}, save_path=tmp_path / "pre.joblib"
    )
    stats = pre.named_transformers_["num"].named_steps["impute"].statistics_
    assert stats.tolist() == [train["age"].median(), train["bmi"].median()]  # 40, 25

    # val/test values never influence the fitted statistics
    pre2, _ = fit_transform_splits(CFG, train, {"val": val.assign(age=[1e9, 1e9])})
    assert (
        pre2.named_transformers_["num"].named_steps["impute"].statistics_.tolist() == stats.tolist()
    )

    v = out["val"]
    assert v["num__age"].iloc[1] == 40.0 and v["num__bmi"].iloc[0] == 25.0
    assert v["num__missingindicator_age"].tolist() == [0.0, 1.0]
    # unseen category -> all-zero one-hot row, no error
    onehot = [c for c in v.columns if c.startswith("cat__sex_")]
    assert v.loc[0, onehot].sum() == 0
    assert f"cat__sex_{MISSING_CATEGORY}" in out["train"].columns
    assert (tmp_path / "pre.joblib").is_file()
    loaded = joblib.load(tmp_path / "pre.joblib")
    assert loaded.transform(test[["age", "bmi", "sex"]]).shape[0] == 1


def test_scaling_option_uses_train_statistics() -> None:
    train, val, _ = _frames()
    pre, out = fit_transform_splits(CFG, train, {"val": val}, scale=True)
    assert abs(out["train"]["num__age"].mean()) < 1e-9
    assert "scale" in pre.named_transformers_["num"].named_steps


def test_label_column_never_enters_matrix() -> None:
    train, _, _ = _frames()
    _, out = fit_transform_splits(CFG, train)
    assert not any("label" in c for c in out["train"].columns)


def test_forbidden_feature_rejected() -> None:
    bad = {**CFG, "features": {"numeric": ["age", "label"], "categorical": []}}
    train, _, _ = _frames()
    with pytest.raises(ValueError, match="forbidden"):
        fit_transform_splits(bad, train)
