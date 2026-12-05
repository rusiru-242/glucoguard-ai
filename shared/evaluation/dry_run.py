"""Dry run: the whole evaluation pipeline with each VALIDATION split standing in for test.

:class:`ValidationStandInSession` has the session interface, but ``read_test_split`` returns the
sibling ``val.parquet`` (its SPLITS.json hash is checked by the Phase 04-06 loaders). It never
reads a test file and writes no lock; its outputs must go to a scratch directory, because the
numbers are validation numbers, not test results.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from shared.utilities.download import sha256_file


class ValidationStandInSession:
    active = True
    validation_stand_in = True

    def __init__(self, root: Path) -> None:
        self.root = root
        self.run: dict[str, Any] = {
            "run": 0,
            "status": "dry_run_on_validation",
            "started_at": "dry run",
            "plan_sha256": sha256_file(root / "configs" / "evaluation_plan.yaml"),
            "git_commit": None,
            "git_dirty": None,
            "test_splits": {},
            "models": {},
        }
        self.record: dict[str, Any] = {"plan": "configs/evaluation_plan.yaml", "runs": [self.run]}

    def read_test_split(self, path: Path, expected_sha256: str) -> pd.DataFrame:
        path = Path(path)
        if path.name != "test.parquet":
            raise ValueError(f"unexpected test path {path}")
        stand_in = path.with_name("val.parquet")
        self.run["test_splits"][str(path)] = f"VALIDATION STAND-IN {stand_in}"
        return pd.read_parquet(stand_in)

    def check_model(self, path: Path, expected_sha256: str) -> None:
        if sha256_file(path) != expected_sha256:
            raise RuntimeError(f"{path} does not match the model_sha256 in its metadata")
        self.run["models"][str(path)] = expected_sha256

    def record_file(self, kind: str, path: Path) -> None:
        self.run.setdefault(kind, {})[str(path)] = sha256_file(path)

    def complete(self, summary: dict[str, Any] | None = None) -> None:
        self.run["status"] = "dry_run_completed"

    def fail(self, error: str) -> None:
        self.run["status"] = "dry_run_failed"


__all__ = ["ValidationStandInSession"]
