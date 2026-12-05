from pathlib import Path

import pytest

from shared.utilities.config import ConfigError, deep_merge, load_config


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid_yaml(tmp_path: Path) -> None:
    cfg = _write(tmp_path / "c.yaml", "experiment:\n  name: test\n  seed: 7\n")
    assert load_config(cfg) == {"experiment": {"name": "test", "seed": 7}}


def test_load_accepts_str_path(tmp_path: Path) -> None:
    cfg = _write(tmp_path / "c.yaml", "a: 1\n")
    assert load_config(str(cfg)) == {"a": 1}


def test_empty_file_returns_empty_dict(tmp_path: Path) -> None:
    assert load_config(_write(tmp_path / "empty.yaml", "")) == {}


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")


def test_invalid_yaml_raises(tmp_path: Path) -> None:
    cfg = _write(tmp_path / "bad.yaml", "a: [1, 2\n")
    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_config(cfg)


def test_non_mapping_top_level_raises(tmp_path: Path) -> None:
    cfg = _write(tmp_path / "list.yaml", "- 1\n- 2\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(cfg)


def test_resolves_relative_to_configs_dir() -> None:
    cfg = load_config("example.yaml")
    assert cfg["experiment"]["name"] == "example"


def test_overrides_are_deep_merged(tmp_path: Path) -> None:
    cfg = _write(tmp_path / "c.yaml", "model:\n  depth: 3\n  lr: 0.1\nseed: 1\n")
    result = load_config(cfg, overrides={"model": {"depth": 5}, "seed": 2})
    assert result == {"model": {"depth": 5, "lr": 0.1}, "seed": 2}


def test_deep_merge_does_not_mutate_inputs() -> None:
    base = {"a": {"b": 1}}
    override = {"a": {"c": 2}}
    merged = deep_merge(base, override)
    assert merged == {"a": {"b": 1, "c": 2}}
    assert base == {"a": {"b": 1}}
    assert override == {"a": {"c": 2}}
