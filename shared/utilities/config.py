"""Load YAML experiment configuration files."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from shared.utilities.paths import get_paths


class ConfigError(ValueError):
    """Raised when a configuration file is missing or malformed."""


def _resolve_config_path(path: Path | str) -> Path:
    """Resolve ``path`` as given, falling back to the project ``configs/`` directory."""
    p = Path(path).expanduser()
    if p.is_file():
        return p.resolve()
    candidate = get_paths().configs / p
    if candidate.is_file():
        return candidate.resolve()
    raise ConfigError(f"Config file not found: {path}")


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base`` (override wins)."""
    merged: dict[str, Any] = copy.deepcopy(dict(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_config(path: Path | str, overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Load a YAML config into a dict.

    ``path`` may be absolute, relative to the working directory, or relative to ``configs/``.
    An empty file yields ``{}``. The top level must be a mapping. ``overrides`` are deep-merged
    on top of the file contents.
    """
    resolved = _resolve_config_path(path)
    try:
        with resolved.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {resolved}: {exc}") from exc

    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"Top level of {resolved} must be a mapping, got {type(data).__name__}")
    return deep_merge(data, overrides) if overrides else data
