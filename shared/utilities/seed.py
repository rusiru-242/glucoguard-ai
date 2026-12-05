"""Set random seeds for reproducible experiments."""

from __future__ import annotations

import os
import random

import numpy as np

DEFAULT_SEED = 42
SEED_ENV_VAR = "GLUCOGUARD_SEED"


def get_default_seed() -> int:
    """Return the seed from ``GLUCOGUARD_SEED`` or :data:`DEFAULT_SEED`."""
    raw = os.environ.get(SEED_ENV_VAR)
    if raw is None or raw.strip() == "":
        return DEFAULT_SEED
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{SEED_ENV_VAR} must be an integer, got {raw!r}") from exc


def set_seed(seed: int | None = None) -> int:
    """Seed Python's ``random``, NumPy's global RNG and ``PYTHONHASHSEED``.

    Model libraries (scikit-learn, XGBoost, LightGBM, CatBoost) should still receive the seed
    explicitly via their ``random_state`` / ``seed`` parameters. Returns the seed used.
    """
    if seed is None:
        seed = get_default_seed()
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**32:
        raise ValueError(f"seed must be an integer in [0, 2**32), got {seed!r}")

    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)  # noqa: NPY002 - legacy global RNG still used by some libraries
    return seed
