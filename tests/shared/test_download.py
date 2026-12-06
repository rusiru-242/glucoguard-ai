import hashlib
from pathlib import Path

import pandas as pd
import pytest
import requests

from shared.utilities.download import (
    ValidationError,
    download_file,
    looks_like_html,
    sha256_file,
    sha256_text,
)
from tests.fakes import FakeResponse, FakeSession

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
URL = "https://example.test/data/FILE.xpt"


def _xpt_bytes() -> bytes:
    return (FIXTURES / "tiny.xpt").read_bytes()


def _xpt_validator(path: Path) -> None:
    if not path.read_bytes().startswith(b"HEADER RECORD*******LIBRARY HEADER RECORD"):
        raise ValidationError("not a SAS transport (XPT) file")
    pd.read_sas(path, format="xport")


class _Sleeps(list[float]):
    def __call__(self, seconds: float) -> None:
        self.append(seconds)


def test_success_streams_to_target_and_hashes(tmp_path: Path) -> None:
    body = _xpt_bytes()
    session = FakeSession().add(URL, FakeResponse(200, body))
    target = tmp_path / "nested" / "FILE.xpt"

    result = download_file(URL, target, session=session, validator=_xpt_validator)

    assert result.status == "ok", result.reason
    assert target.read_bytes() == body
    assert result.sha256 == hashlib.sha256(body).hexdigest() == sha256_file(target)
    assert result.bytes == len(body)
    assert result.attempts == 1
    assert not (tmp_path / "nested" / "FILE.xpt.part").exists()
    assert session.calls[0][1]["headers"]["User-Agent"].startswith("Mozilla/5.0")
    assert session.calls[0][1]["stream"] is True


def test_retries_with_exponential_backoff_then_succeeds(tmp_path: Path) -> None:
    session = FakeSession().add(
        URL,
        requests.ConnectionError("reset"),
        FakeResponse(503, b"busy"),
        FakeResponse(200, b"payload"),
    )
    sleeps = _Sleeps()
    result = download_file(
        URL, tmp_path / "f.bin", session=session, retries=3, backoff=1.5, sleep=sleeps
    )
    assert result.status == "ok"
    assert result.attempts == 3
    assert sleeps == [1.5, 3.0]


def test_gives_up_after_retries_without_raising(tmp_path: Path) -> None:
    session = FakeSession().add(URL, requests.Timeout("slow"))
    sleeps = _Sleeps()
    target = tmp_path / "f.bin"
    result = download_file(URL, target, session=session, retries=3, sleep=sleeps)
    assert result.status == "failed"
    assert result.attempts == 3
    assert "Timeout" in result.reason
    assert len(sleeps) == 2
    assert not target.exists()
    assert not target.with_name("f.bin.part").exists()


def test_http_404_is_not_retried(tmp_path: Path) -> None:
    session = FakeSession().add(URL, FakeResponse(404, b"<html>nope</html>"))
    result = download_file(URL, tmp_path / "f.xpt", session=session, sleep=_Sleeps())
    assert result.status == "failed"
    assert result.attempts == 1
    assert "HTTP 404" in result.reason


def test_html_page_with_http_200_is_rejected(tmp_path: Path) -> None:
    html = (FIXTURES / "html_error_page.html").read_bytes()
    session = FakeSession().add(URL, FakeResponse(200, html))
    target = tmp_path / "DEMO_X.xpt"
    result = download_file(
        URL, target, session=session, validator=_xpt_validator, retries=2, sleep=_Sleeps()
    )
    assert result.status == "failed"
    assert "HTML" in result.reason
    assert not target.exists()


def test_non_xpt_binary_rejected_by_validator(tmp_path: Path) -> None:
    session = FakeSession().add(URL, FakeResponse(200, b"\x00\x01not an xpt file"))
    result = download_file(
        URL, tmp_path / "x.xpt", session=session, validator=_xpt_validator, retries=1
    )
    assert result.status == "failed"
    assert "XPT" in result.reason


def test_skips_when_checksum_matches(tmp_path: Path) -> None:
    target = tmp_path / "f.xpt"
    target.write_bytes(_xpt_bytes())
    session = FakeSession()
    result = download_file(URL, target, session=session, expected_sha256=sha256_file(target))
    assert result.status == "skipped"
    assert "checksum matches" in result.reason
    assert session.calls == []


def test_redownloads_when_checksum_differs(tmp_path: Path) -> None:
    target = tmp_path / "f.bin"
    target.write_bytes(b"old")
    session = FakeSession().add(URL, FakeResponse(200, b"new"))
    result = download_file(
        URL, target, session=session, expected_sha256=hashlib.sha256(b"new").hexdigest()
    )
    assert result.status == "ok"
    assert target.read_bytes() == b"new"


def test_force_redownloads_even_if_checksum_matches(tmp_path: Path) -> None:
    target = tmp_path / "f.bin"
    target.write_bytes(b"same")
    session = FakeSession().add(URL, FakeResponse(200, b"same"))
    result = download_file(
        URL, target, session=session, force=True, expected_sha256=sha256_file(target)
    )
    assert result.status == "ok"
    assert len(session.calls) == 1


def test_existing_valid_file_without_checksum_is_skipped(tmp_path: Path) -> None:
    target = tmp_path / "f.xpt"
    target.write_bytes(_xpt_bytes())
    result = download_file(URL, target, session=FakeSession(), validator=_xpt_validator)
    assert result.status == "skipped"


def test_existing_html_file_is_replaced(tmp_path: Path) -> None:
    target = tmp_path / "f.xpt"
    target.write_bytes((FIXTURES / "html_error_page.html").read_bytes())
    session = FakeSession().add(URL, FakeResponse(200, _xpt_bytes()))
    result = download_file(URL, target, session=session, validator=_xpt_validator)
    assert result.status == "ok"
    assert target.read_bytes() == _xpt_bytes()


def test_dry_run_touches_nothing(tmp_path: Path) -> None:
    session = FakeSession()
    target = tmp_path / "f.xpt"
    result = download_file(URL, target, session=session, dry_run=True)
    assert result.status == "dry_run"
    assert session.calls == []
    assert not target.exists()


def test_validator_crash_is_reported_not_raised(tmp_path: Path) -> None:
    def boom(_: Path) -> None:
        raise RuntimeError("bug")

    session = FakeSession().add(URL, FakeResponse(200, b"data"))
    result = download_file(URL, tmp_path / "f", session=session, validator=boom, retries=1)
    assert result.status == "failed"
    assert "bug" in result.reason


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"<!DOCTYPE html><html>", True), (b"  <html><body>", True), (b"HEADER RECORD***", False)],
)
def test_looks_like_html(tmp_path: Path, content: bytes, expected: bool) -> None:
    p = tmp_path / "x"
    p.write_bytes(content)
    assert looks_like_html(p) is expected


def test_sha256_text_ignores_line_endings(tmp_path: Path) -> None:
    """A CRLF (Windows checkout) and an LF (Linux CI) copy of a text file hash the same."""
    lf, crlf = tmp_path / "lf.json", tmp_path / "crlf.json"
    lf.write_bytes(b'{\n "a": 1\n}\n')
    crlf.write_bytes(b'{\r\n "a": 1\r\n}\r\n')
    assert sha256_file(lf) != sha256_file(crlf)
    assert sha256_text(lf) == sha256_text(crlf) == hashlib.sha256(lf.read_bytes()).hexdigest()
