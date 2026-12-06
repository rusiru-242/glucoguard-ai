"""scripts/check_report_numbers.py: numbers in documents must come from committed result files."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from shared.utilities.paths import get_project_root

SCRIPT = get_project_root() / "scripts" / "check_report_numbers.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_report_numbers", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


crn = _load()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "r.json").write_text(
        json.dumps(
            {"auc": 0.77024, "n": 14913, "sens": 0.7978, "diff": -0.0064, "note": "flags 51.5%"}
        ),
        encoding="utf-8",
    )
    (tmp_path / "cohort.md").write_text("| test | 4,826 |\nCI 0.756-0.784\n", encoding="utf-8")
    return tmp_path


def _check(root: Path, body: str) -> list[str]:
    doc = root / "doc.md"
    doc.write_text(body, encoding="utf-8")
    return [f"{f.token}: {f.reason}" for f in crn.check_document(doc, root).findings]


def test_numbers_match_their_sources_at_shown_precision(root: Path) -> None:
    body = (
        "<!-- numbers: r.json, cohort.md -->\n"
        "ROC-AUC 0.770 (0.756-0.784), n = 14,913 and 4,826; sensitivity 79.8% (0.80);"
        " flags 51.5 %; difference 0.0064 or -0.0064.\n"
    )
    assert _check(root, body) == []


def test_unmatched_number_is_reported(root: Path) -> None:
    findings = _check(root, "<!-- numbers: r.json -->\nROC-AUC 0.771 and n = 14,914\n")
    assert findings == ["0.771: not found in: r.json", "14,914: not found in: r.json"]


def test_skips_small_integers_years_headings_code_and_links(root: Path) -> None:
    body = (
        "<!-- numbers: r.json -->\n"
        "## 6.1 Results 0.999\n"
        "Phase 12 of 2026, 5 folds, `0.123`, [link](https://x.org/0.555), <!-- 0.444 -->\n"
        "```\n0.333\n```\n"
    )
    assert _check(root, body) == []


def test_result_like_number_outside_region_fails(root: Path) -> None:
    body = "Python 3.11 is fine.\nROC-AUC 0.770 has no source.\n<!-- numbers: off -->\n0.12\n"
    assert _check(root, body) == ["0.770: result-like number outside a numbers region"]


def test_missing_source_file_fails(root: Path) -> None:
    assert _check(root, "<!-- numbers: nope.json -->\ntext\n") == [
        "nope.json: source file not found"
    ]


def test_repository_documents_pass() -> None:
    assert crn.main([]) == 0
