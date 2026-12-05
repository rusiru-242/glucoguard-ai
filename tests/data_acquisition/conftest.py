"""A miniature project (tmp root + small config) built from tests/fixtures."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def mini_cfg() -> dict[str, Any]:
    return {
        "download": {"retries": 2, "backoff_seconds": 0.0, "timeout_seconds": 5},
        "manifests": {
            "early_detection": "datasets/early_detection/MANIFEST.json",
            "complications": "datasets/complications/MANIFEST.json",
            "readmission": "datasets/readmission/MANIFEST.json",
        },
        "nhanes": {
            "url_template": "https://cdc.test/{start_year}/{file}.xpt",
            "doc_template": "https://cdc.test/{start_year}/{file}.htm",
            "validation": {"reader": "xpt", "min_rows": 1, "required_columns": ["SEQN"]},
            "sets": {
                "nhanes": {
                    "label": "NHANES mini",
                    "module": "early_detection",
                    "required": True,
                    "target_dir": "datasets/early_detection/raw/nhanes",
                    "components": ["DEMO"],
                    "cycles": [
                        {"cycle": "2011-2012", "start_year": 2011, "suffix": "_G", "role": "train"}
                    ],
                },
                "nhanes_neuropathy": {
                    "label": "Neuropathy mini",
                    "module": "complications",
                    "required": False,
                    "target_dir": "datasets/complications/raw/nhanes_1999_2004",
                    "cycles": [
                        {"cycle": "1999-2000", "start_year": 1999, "files": {"LEXPN": "LEXPN"}}
                    ],
                },
            },
        },
        "linked_mortality": {
            "base_url": "https://ftp.test/lmf",
            "file_template": "NHANES_{years}_MORT_2019_PUBLIC.dat",
            "module": "complications",
            "target_dir": "datasets/complications/raw/linked_mortality",
            "read_in_program": {
                "file": "R_ReadInProgramAllSurveys.R",
                "required": True,
                "section_marker": "NHANES VERSION",
            },
            "validation": {
                "reader": "lmf",
                "min_rows": 1,
                "required_columns": ["SEQN", "MORTSTAT"],
            },
            "sets": {
                "linked_mortality": {"label": "LMF mini", "required": True, "years": ["2011_2012"]},
                "linked_mortality_neuropathy": {"label": "LMF old", "required": False, "years": []},
            },
        },
        "uci_readmission": {
            "label": "UCI mini",
            "module": "readmission",
            "required": True,
            "target_dir": "datasets/readmission/raw/uci_130",
            "dataset_page": "https://uci.test/dataset/296",
            "zip_href_regex": r"/static/public/296/[^\"'\s\\]+\.zip",
            "fallback_csv_url": "https://uci.test/static/public/296/data.csv",
            "ucimlrepo_id": 296,
            "files": {
                "diabetic_data.csv": {
                    "validation": {
                        "reader": "csv",
                        "rows": 2,
                        "required_columns": ["encounter_id", "patient_nbr", "readmitted"],
                    }
                },
                "IDS_mapping.csv": {
                    "validation": {"reader": "csv_raw", "contains": ["admission_type_id"]}
                },
            },
        },
        "pima": {
            "label": "Pima mini",
            "module": "early_detection",
            "required": True,
            "target_dir": "datasets/early_detection/external/pima",
            "file": "diabetes.csv",
            "url": "https://pima.test/diabetes.csv",
            "openml_data_id": 37,
            "openml_rename": {},
            "openml_outcome_map": {},
            "validation": {
                "reader": "csv",
                "rows": 2,
                "n_columns": 9,
                "required_columns": ["Outcome"],
            },
        },
    }


@pytest.fixture
def fixture_bytes() -> dict[str, bytes]:
    return {
        "xpt": (FIXTURES / "tiny.xpt").read_bytes(),
        "r_program": (FIXTURES / "R_ReadInProgram_excerpt.R").read_bytes(),
        "lmf": (FIXTURES / "NHANES_TEST_MORT_2019_PUBLIC.dat").read_bytes(),
        "pima": (FIXTURES / "pima_tiny.csv").read_bytes(),
        "page": (FIXTURES / "uci_dataset_page.html").read_bytes(),
        "ids": (FIXTURES / "IDS_mapping_tiny.csv").read_bytes(),
        "html": (FIXTURES / "html_error_page.html").read_bytes(),
    }


def copy_fixture(name: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / name, dest)
    return dest
