import os
import random

import numpy as np
import pytest

from shared.utilities.seed import DEFAULT_SEED, SEED_ENV_VAR, get_default_seed, set_seed


def _draw() -> tuple[float, float]:
    return random.random(), float(np.random.rand())  # noqa: NPY002


def test_same_seed_is_reproducible() -> None:
    set_seed(123)
    first = _draw()
    set_seed(123)
    assert _draw() == first


def test_different_seeds_differ() -> None:
    set_seed(1)
    a = _draw()
    set_seed(2)
    assert _draw() != a


def test_sets_pythonhashseed() -> None:
    set_seed(99)
    assert os.environ["PYTHONHASHSEED"] == "99"


def test_returns_seed() -> None:
    assert set_seed(5) == 5


def test_default_seed_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SEED_ENV_VAR, raising=False)
    assert get_default_seed() == DEFAULT_SEED
    assert set_seed() == DEFAULT_SEED


def test_default_seed_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SEED_ENV_VAR, "2024")
    assert set_seed() == 2024


def test_invalid_env_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SEED_ENV_VAR, "abc")
    with pytest.raises(ValueError):
        get_default_seed()


@pytest.mark.parametrize("bad", [-1, 2**32, 1.5, True, "7"])
def test_invalid_seed_values(bad: object) -> None:
    with pytest.raises(ValueError):
        set_seed(bad)  # type: ignore[arg-type]
