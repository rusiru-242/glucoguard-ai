"""Resolve project directories independent of the current working directory.

The project root is located from this file's position (``shared/utilities/paths.py``) and can be
overridden with the ``GLUCOGUARD_ROOT`` environment variable (useful in containers or tests).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ROOT_ENV_VAR = "GLUCOGUARD_ROOT"

DatasetModule = Literal["early_detection", "complications", "readmission"]
DatasetStage = Literal["raw", "interim", "processed"]

DATASET_MODULES: tuple[str, ...] = ("early_detection", "complications", "readmission")
DATASET_STAGES: tuple[str, ...] = ("raw", "interim", "processed")


def get_project_root() -> Path:
    """Return the absolute project root directory."""
    override = os.environ.get(ROOT_ENV_VAR)
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ProjectPaths:
    """Well-known project directories, all derived from ``root``."""

    root: Path

    @property
    def datasets(self) -> Path:
        return self.root / "datasets"

    @property
    def modules(self) -> Path:
        return self.root / "modules"

    @property
    def configs(self) -> Path:
        return self.root / "configs"

    @property
    def models(self) -> Path:
        return self.root / "models"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def notebooks(self) -> Path:
        return self.root / "notebooks"

    @property
    def scripts(self) -> Path:
        return self.root / "scripts"

    @property
    def documentation(self) -> Path:
        return self.root / "documentation"

    def dataset_dir(self, module: DatasetModule | str, stage: DatasetStage | str) -> Path:
        """Return ``datasets/<module>/<stage>``, validating both names."""
        if module not in DATASET_MODULES:
            raise ValueError(
                f"Unknown dataset module {module!r}; expected one of {DATASET_MODULES}"
            )
        if stage not in DATASET_STAGES:
            raise ValueError(f"Unknown dataset stage {stage!r}; expected one of {DATASET_STAGES}")
        return self.datasets / module / stage


def get_paths(root: Path | str | None = None) -> ProjectPaths:
    """Return :class:`ProjectPaths` for ``root`` (defaults to :func:`get_project_root`)."""
    resolved = Path(root).expanduser().resolve() if root is not None else get_project_root()
    return ProjectPaths(root=resolved)


def ensure_dir(path: Path | str) -> Path:
    """Create ``path`` (and parents) if missing and return it as a :class:`Path`."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
