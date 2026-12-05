import shutil
import subprocess
from collections import Counter

import pytest

from shared.data_acquisition.specs import (
    all_specs,
    lmf_specs,
    load_datasets_config,
    nhanes_specs,
)
from shared.utilities.paths import get_project_root


@pytest.fixture(scope="module")
def cfg() -> dict:
    return load_datasets_config()


def test_nhanes_main_set_matches_config(cfg: dict) -> None:
    s = cfg["nhanes"]["sets"]["nhanes"]
    specs = nhanes_specs(cfg, "nhanes")
    expected = sum(len(s["components"]) + len(c.get("extra_components", [])) for c in s["cycles"])
    assert len(specs) == expected
    assert {sp.cycle for sp in specs} == {c["cycle"] for c in s["cycles"]}
    assert all(sp.required and sp.module == "early_detection" for sp in specs)


def test_blood_pressure_files_per_cycle(cfg: dict) -> None:
    names = {sp.name for sp in nhanes_specs(cfg, "nhanes")}
    assert {"BPX_G.xpt", "BPX_H.xpt", "BPX_I.xpt", "BPXO_J.xpt", "BPXO_L.xpt"} <= names
    assert "BPX_L.xpt" not in names
    assert "BPX_J.xpt" not in names


def test_test_cycle_is_held_out(cfg: dict) -> None:
    roles = {sp.cycle: sp.role for sp in nhanes_specs(cfg, "nhanes")}
    assert roles["2021-2023"] == "test"
    assert {r for c, r in roles.items() if c != "2021-2023"} == {"train"}


def test_nhanes_url_and_path(cfg: dict) -> None:
    sp = next(s for s in nhanes_specs(cfg, "nhanes") if s.name == "DEMO_L.xpt")
    assert sp.url == "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/DEMO_L.xpt"
    assert sp.doc_url and sp.doc_url.endswith("/2021/DataFiles/DEMO_L.htm")
    assert sp.path == "datasets/early_detection/raw/nhanes/2021-2023/DEMO_L.xpt"


def test_neuropathy_set_is_optional_with_looked_up_names(cfg: dict) -> None:
    specs = nhanes_specs(cfg, "nhanes_neuropathy")
    assert specs and not any(s.required for s in specs)
    names = {s.name for s in specs}
    assert {
        "LEXPN.xpt",
        "LEXPN_B.xpt",
        "LEXPN_C.xpt",
        "LAB10.xpt",
        "L10_B.xpt",
        "L10_C.xpt",
    } <= names
    assert all(s.path.startswith("datasets/complications/raw/nhanes_1999_2004/") for s in specs)
    assert next(s for s in specs if s.name == "DEMO.xpt").url.endswith(
        "/Public/1999/DataFiles/DEMO.xpt"
    )


def test_lmf_file_names_keep_underscores(cfg: dict) -> None:
    names = [s.name for s in lmf_specs(cfg, "linked_mortality")]
    assert "R_ReadInProgramAllSurveys.R" in names
    assert "NHANES_2011_2012_MORT_2019_PUBLIC.dat" in names
    assert all("MORT_2019" in n for n in names if n.endswith(".dat"))
    assert not any(s.required for s in lmf_specs(cfg, "linked_mortality_neuropathy"))


def test_every_target_is_unique_and_inside_datasets(cfg: dict) -> None:
    paths = [s.path for s in all_specs(cfg)]
    assert not [p for p, n in Counter(paths).items() if n > 1]
    assert all(p.startswith("datasets/") for p in paths)
    assert not any(
        p.startswith("datasets/complications/raw/nhanes/") for p in paths
    ), "Module B must reuse early_detection/raw/nhanes, not download it twice"


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_all_data_targets_are_git_ignored_but_manifests_are_not(cfg: dict) -> None:
    root = get_project_root()
    if not (root / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [s.path for s in all_specs(cfg)] + [s.path + ".part" for s in all_specs(cfg)[:1]]
    out = subprocess.run(
        ["git", "check-ignore", "--no-index", *paths], cwd=root, capture_output=True, text=True
    )
    assert set(out.stdout.split()) == set(paths)
    manifests = list(cfg["manifests"].values())
    out = subprocess.run(
        ["git", "check-ignore", "--no-index", *manifests], cwd=root, capture_output=True, text=True
    )
    assert out.stdout.strip() == ""


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_no_data_files_are_tracked() -> None:
    """check-ignore --no-index only tests the rules; this catches files already committed."""
    root = get_project_root()
    if not (root / ".git").exists():
        pytest.skip("not a git checkout")
    out = subprocess.run(
        ["git", "ls-files", "datasets"], cwd=root, capture_output=True, text=True, check=True
    )
    data_dirs = {"raw", "interim", "external", "processed"}
    tracked = [
        p
        for p in out.stdout.splitlines()
        if data_dirs & set(p.split("/")[2:-1]) and not p.endswith(".gitkeep")
    ]
    assert tracked == [], f"raw/processed data tracked by git: {tracked}"
