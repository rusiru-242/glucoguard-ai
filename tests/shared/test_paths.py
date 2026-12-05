from pathlib import Path

import pytest

from shared.utilities.paths import (
    ROOT_ENV_VAR,
    ensure_dir,
    get_paths,
    get_project_root,
)


def test_project_root_contains_claude_md(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ROOT_ENV_VAR, raising=False)
    root = get_project_root()
    assert (root / "CLAUDE.md").is_file()
    assert (root / "shared" / "utilities").is_dir()


def test_root_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ROOT_ENV_VAR, str(tmp_path))
    assert get_project_root() == tmp_path.resolve()
    assert get_paths().configs == tmp_path.resolve() / "configs"


def test_standard_directories(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    root = tmp_path.resolve()
    assert paths.root == root
    assert paths.datasets == root / "datasets"
    assert paths.models == root / "models"
    assert paths.reports == root / "reports"
    assert paths.configs == root / "configs"


def test_dataset_dir_valid(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    expected = tmp_path.resolve() / "datasets" / "readmission" / "raw"
    assert paths.dataset_dir("readmission", "raw") == expected


@pytest.mark.parametrize(("module", "stage"), [("unknown", "raw"), ("readmission", "final")])
def test_dataset_dir_invalid(tmp_path: Path, module: str, stage: str) -> None:
    with pytest.raises(ValueError):
        get_paths(tmp_path).dataset_dir(module, stage)


def test_real_dataset_dirs_exist() -> None:
    paths = get_paths()
    for module in ("early_detection", "complications", "readmission"):
        for stage in ("raw", "interim", "processed"):
            assert paths.dataset_dir(module, stage).is_dir()


def test_ensure_dir_creates_nested(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "c"
    assert ensure_dir(target) == target
    assert target.is_dir()
    ensure_dir(target)  # idempotent
