import json
from pathlib import Path

from shared.data_acquisition.manifest import Manifest
from shared.data_acquisition.readers import check_file
from shared.data_acquisition.report import format_table
from shared.data_acquisition.specs import FileSpec
from tests.data_acquisition.conftest import copy_fixture


def _spec(path: str, **validation: object) -> FileSpec:
    return FileSpec(
        dataset="d",
        label="D",
        module="m",
        path=path,
        url="u",
        required=True,
        validation=dict(validation),
    )


def test_manifest_roundtrip_sorted_and_stable(tmp_path: Path) -> None:
    path = tmp_path / "MANIFEST.json"
    m = Manifest(path, "early_detection")
    m.upsert("b.csv", url="u2", sha256="2" * 64, bytes=2, rows=1, cols=1, ignored="x")
    m.upsert("a.csv", url="u1", sha256="1" * 64, bytes=1, downloaded_at="2026-01-01T00:00:00+00:00")
    m.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["module"] == "early_detection"
    assert [e["file"] for e in data["files"]] == ["a.csv", "b.csv"]
    assert "ignored" not in data["files"][1]

    loaded = Manifest.load(path, "early_detection")
    assert loaded.sha256("a.csv") == "1" * 64
    assert loaded.sha256("missing.csv") is None

    before = path.stat().st_mtime_ns
    loaded.save()  # unchanged content -> file not rewritten
    assert path.stat().st_mtime_ns == before


def test_xpt_reader_counts_rows_and_cols(tmp_path: Path) -> None:
    p = copy_fixture("tiny.xpt", tmp_path / "t.xpt")
    check = check_file(_spec("t.xpt", reader="xpt", min_rows=1, required_columns=["SEQN"]), p)
    assert check.valid and (check.rows, check.cols) == (3, 2)


def test_xpt_reader_flags_missing_column(tmp_path: Path) -> None:
    p = copy_fixture("tiny.xpt", tmp_path / "t.xpt")
    check = check_file(_spec("t.xpt", reader="xpt", required_columns=["RIAGENDR"]), p)
    assert not check.valid and "RIAGENDR" in check.problems[0]


def test_html_saved_as_xpt_is_invalid(tmp_path: Path) -> None:
    p = copy_fixture("html_error_page.html", tmp_path / "DEMO.xpt")
    check = check_file(_spec("DEMO.xpt", reader="xpt"), p)
    assert check.problems == ["file is an HTML page, not data"]


def test_csv_rules(tmp_path: Path) -> None:
    p = copy_fixture("pima_tiny.csv", tmp_path / "p.csv")
    ok = check_file(
        _spec("p.csv", reader="csv", rows=2, n_columns=9, required_columns=["Outcome"]), p
    )
    assert ok.valid and (ok.rows, ok.cols) == (2, 9)
    bad = check_file(_spec("p.csv", reader="csv", rows=768), p)
    assert bad.problems == ["expected 768 rows, found 2"]


def test_missing_file(tmp_path: Path) -> None:
    check = check_file(_spec("x.csv", reader="csv"), tmp_path / "x.csv")
    assert check.problems == ["file missing"]


def test_format_table_aligns() -> None:
    text = format_table(["a", "bbb"], [["long value", 1]])
    header, sep, row = text.splitlines()
    assert header.index("|") == row.index("|") == sep.index("+")
