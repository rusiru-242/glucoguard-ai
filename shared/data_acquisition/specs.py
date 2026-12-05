"""Expand ``configs/datasets.yaml`` into a flat list of expected files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared.utilities.config import load_config

DATASETS_CONFIG = "datasets.yaml"

#: Display order of datasets in summaries.
DATASET_ORDER: tuple[str, ...] = (
    "nhanes",
    "nhanes_neuropathy",
    "linked_mortality",
    "linked_mortality_neuropathy",
    "uci_readmission",
    "pima",
)


@dataclass(frozen=True)
class FileSpec:
    """One expected data file."""

    dataset: str
    label: str
    module: str
    path: str  # POSIX path relative to the project root
    url: str
    required: bool
    validation: dict[str, Any] = field(default_factory=dict, hash=False, compare=False)
    cycle: str | None = None
    role: str | None = None
    component: str | None = None
    doc_url: str | None = None

    @property
    def name(self) -> str:
        return Path(self.path).name

    def abs_path(self, root: Path) -> Path:
        return root / self.path


def load_datasets_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load ``configs/datasets.yaml`` (or ``path``)."""
    return load_config(path if path is not None else DATASETS_CONFIG)


def _join(*parts: str) -> str:
    return "/".join(p.strip("/") for p in parts if p)


def nhanes_specs(cfg: dict[str, Any], set_name: str) -> list[FileSpec]:
    """Files for one NHANES set (``nhanes`` or ``nhanes_neuropathy``)."""
    nh = cfg["nhanes"]
    s = nh["sets"][set_name]
    specs: list[FileSpec] = []
    for cyc in s["cycles"]:
        if "files" in cyc:  # explicit, looked-up names (older cycles)
            files: dict[str, str] = dict(cyc["files"])
        else:
            comps = list(s.get("components", [])) + list(cyc.get("extra_components", []))
            files = {c: f"{c}{cyc.get('suffix', '')}" for c in comps}
        for component, file in files.items():
            fmt = {"start_year": cyc["start_year"], "file": file}
            specs.append(
                FileSpec(
                    dataset=set_name,
                    label=s["label"],
                    module=s["module"],
                    path=_join(s["target_dir"], cyc["cycle"], f"{file}.xpt"),
                    url=nh["url_template"].format(**fmt),
                    doc_url=nh["doc_template"].format(**fmt),
                    required=bool(s["required"]),
                    validation=dict(nh["validation"]),
                    cycle=cyc["cycle"],
                    role=cyc.get("role"),
                    component=component,
                )
            )
    return specs


def lmf_program_spec(cfg: dict[str, Any]) -> FileSpec:
    lm = cfg["linked_mortality"]
    prog = lm["read_in_program"]
    return FileSpec(
        dataset="linked_mortality",
        label=lm["sets"]["linked_mortality"]["label"],
        module=lm["module"],
        path=_join(lm["target_dir"], prog["file"]),
        url=_join(lm["base_url"], prog["file"]),
        required=bool(prog.get("required", True)),
        validation={"reader": "r_program", "section_marker": prog.get("section_marker")},
        component="R_READ_IN_PROGRAM",
    )


def lmf_specs(cfg: dict[str, Any], set_name: str) -> list[FileSpec]:
    """LMF ``.dat`` files for one set; the R program is included in ``linked_mortality``."""
    lm = cfg["linked_mortality"]
    s = lm["sets"][set_name]
    specs = [lmf_program_spec(cfg)] if set_name == "linked_mortality" else []
    for years in s["years"]:
        file = lm["file_template"].format(years=years)
        specs.append(
            FileSpec(
                dataset=set_name,
                label=s["label"],
                module=lm["module"],
                path=_join(lm["target_dir"], file),
                url=_join(lm["base_url"], file),
                required=bool(s["required"]),
                validation=dict(lm["validation"]),
                cycle=str(years).replace("_", "-"),
                component="LMF",
            )
        )
    return specs


def uci_specs(cfg: dict[str, Any]) -> list[FileSpec]:
    u = cfg["uci_readmission"]
    return [
        FileSpec(
            dataset="uci_readmission",
            label=u["label"],
            module=u["module"],
            path=_join(u["target_dir"], file),
            url=u["dataset_page"],
            required=bool(u["required"]),
            validation=dict(meta.get("validation", {})),
        )
        for file, meta in u["files"].items()
    ]


def pima_specs(cfg: dict[str, Any]) -> list[FileSpec]:
    p = cfg["pima"]
    return [
        FileSpec(
            dataset="pima",
            label=p["label"],
            module=p["module"],
            path=_join(p["target_dir"], p["file"]),
            url=p["url"],
            required=bool(p["required"]),
            validation=dict(p["validation"]),
        )
    ]


def all_specs(cfg: dict[str, Any]) -> list[FileSpec]:
    """Every expected file, in download order."""
    return (
        nhanes_specs(cfg, "nhanes")
        + nhanes_specs(cfg, "nhanes_neuropathy")
        + lmf_specs(cfg, "linked_mortality")
        + lmf_specs(cfg, "linked_mortality_neuropathy")
        + uci_specs(cfg)
        + pima_specs(cfg)
    )


def dataset_labels(cfg: dict[str, Any]) -> dict[str, str]:
    """Map dataset key -> human label."""
    return {s.dataset: s.label for s in all_specs(cfg)}
