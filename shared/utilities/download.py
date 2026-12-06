"""Resilient HTTP file downloader.

Streams to ``<target>.part``, validates, then atomically renames into place. Retries with
exponential backoff, never raises for a single failed file, and returns a
:class:`DownloadResult` record describing what happened.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 60.0
DEFAULT_RETRIES = 3
DEFAULT_BACKOFF = 2.0
DEFAULT_CHUNK = 1 << 20  # 1 MiB
PROGRESS_EVERY = 10 << 20  # log progress every 10 MiB

Status = Literal["ok", "skipped", "failed", "dry_run"]
Validator = Callable[[Path], None]

#: HTTP status codes worth retrying; other 4xx errors fail immediately.
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


class ValidationError(Exception):
    """Raised by a validator when a downloaded file is not what we expected."""


class _NonRetryable(Exception):
    """Internal: a failure that retrying will not fix (e.g. HTTP 404)."""


class _Response(Protocol):
    status_code: int
    headers: Any

    def iter_content(self, chunk_size: int) -> Any: ...
    def close(self) -> None: ...


class HttpSession(Protocol):
    """Minimal subset of :class:`requests.Session` used here (eases mocking)."""

    def get(self, url: str, **kwargs: Any) -> Any: ...


@dataclass
class DownloadResult:
    """Outcome of one file download."""

    url: str
    target: Path
    status: Status
    reason: str = ""
    sha256: str | None = None
    bytes: int | None = None
    attempts: int = 0
    dataset: str = ""
    required: bool = True

    @property
    def ok(self) -> bool:
        return self.status in ("ok", "skipped", "dry_run")


def sha256_file(path: Path | str, chunk_size: int = DEFAULT_CHUNK) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(path: Path | str) -> str:
    """SHA-256 of a UTF-8 text file with its line endings normalised to LF.

    Use for committed text files (metadata.json, YAML configs) whose hash is stored in the repo:
    a Windows checkout (core.autocrlf=true) has CRLF and Linux has LF, so a raw-byte hash would
    differ between machines. Binary artefacts keep :func:`sha256_file`.
    """
    text = Path(path).read_text(encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def looks_like_html(path: Path | str, probe_bytes: int = 1024) -> bool:
    """True if the start of the file looks like an HTML page (e.g. a CDC error page)."""
    with Path(path).open("rb") as fh:
        head = fh.read(probe_bytes).lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html", b"<?xml")) or b"<html" in head


def reject_html(path: Path) -> None:
    """Validator: fail if the file is empty or is an HTML page."""
    if path.stat().st_size == 0:
        raise ValidationError("file is empty")
    if looks_like_html(path):
        raise ValidationError("server returned an HTML page instead of the data file")


def default_session(user_agent: str = DEFAULT_USER_AGENT) -> HttpSession:
    """Create a :class:`requests.Session` with a browser User-Agent."""
    import requests

    session = requests.Session()
    session.headers.update({"User-Agent": user_agent})
    return cast(HttpSession, session)


def _part_path(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def check_existing(
    target: Path, expected_sha256: str | None, validator: Validator | None
) -> tuple[bool, str, str | None]:
    """Return (can_skip, reason, sha) for an existing target file."""
    sha = sha256_file(target)
    if expected_sha256:
        if sha == expected_sha256:
            return True, "exists, checksum matches", sha
        return False, "exists but checksum differs from manifest", sha
    try:
        reject_html(target)
        if validator is not None:
            validator(target)
    except ValidationError as exc:
        return False, f"exists but invalid ({exc})", sha
    except Exception as exc:  # noqa: BLE001 - a broken file must never crash the run
        return False, f"exists but unreadable ({exc})", sha
    return True, "exists and valid (no recorded checksum yet)", sha


def _stream_once(
    session: HttpSession,
    url: str,
    part: Path,
    *,
    timeout: float,
    chunk_size: int,
    user_agent: str,
) -> tuple[str, int]:
    """Download ``url`` into ``part``. Return (sha256, bytes)."""
    response: _Response = session.get(
        url, stream=True, timeout=timeout, headers={"User-Agent": user_agent}
    )
    try:
        status = int(response.status_code)
        if status != 200:
            msg = f"HTTP {status}"
            if status in RETRYABLE_STATUS:
                raise OSError(msg)
            raise _NonRetryable(msg)

        digest = hashlib.sha256()
        written = 0
        next_report = PROGRESS_EVERY
        with part.open("wb") as fh:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                fh.write(chunk)
                digest.update(chunk)
                written += len(chunk)
                if written >= next_report:
                    log.info("  ... %s: %.1f MiB", part.name, written / (1 << 20))
                    next_report += PROGRESS_EVERY
        return digest.hexdigest(), written
    finally:
        response.close()


def download_file(
    url: str,
    target: Path | str,
    *,
    expected_sha256: str | None = None,
    validator: Validator | None = None,
    force: bool = False,
    dry_run: bool = False,
    session: HttpSession | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    backoff: float = DEFAULT_BACKOFF,
    chunk_size: int = DEFAULT_CHUNK,
    user_agent: str = DEFAULT_USER_AGENT,
    dataset: str = "",
    required: bool = True,
    sleep: Callable[[float], None] = time.sleep,
) -> DownloadResult:
    """Download ``url`` to ``target``; never raises for network or validation errors.

    - Skips an existing file whose SHA-256 equals ``expected_sha256`` (or, with no recorded
      checksum, which passes ``validator``), unless ``force``.
    - ``dry_run`` reports what would happen without touching the network or disk.
    - Every download is checked: non-empty, not HTML, then ``validator`` (if given).
    """
    target = Path(target)
    result = DownloadResult(
        url=url, target=target, status="failed", dataset=dataset, required=required
    )

    try:
        if target.exists() and not force:
            can_skip, reason, sha = check_existing(target, expected_sha256, validator)
            if can_skip:
                result.status, result.reason, result.sha256 = "skipped", reason, sha
                result.bytes = target.stat().st_size
                log.info("skip  %s (%s)", target.name, reason)
                return result
            log.warning("redo  %s (%s)", target.name, reason)

        if dry_run:
            result.status, result.reason = "dry_run", "would download"
            log.info("plan  %s <- %s", target.name, url)
            return result

        target.parent.mkdir(parents=True, exist_ok=True)
        part = _part_path(target)
        own_session = session is None
        http = session if session is not None else default_session(user_agent)
        try:
            for attempt in range(1, retries + 1):
                result.attempts = attempt
                started = time.monotonic()
                try:
                    sha, size = _stream_once(
                        http,
                        url,
                        part,
                        timeout=timeout,
                        chunk_size=chunk_size,
                        user_agent=user_agent,
                    )
                    reject_html(part)
                    if validator is not None:
                        validator(part)
                    os.replace(part, target)
                except _NonRetryable as exc:
                    result.reason = str(exc)
                    part.unlink(missing_ok=True)
                    break
                except Exception as exc:  # noqa: BLE001 - retry anything else
                    result.reason = f"{type(exc).__name__}: {exc}"
                    part.unlink(missing_ok=True)
                    if attempt < retries:
                        delay = backoff * (2 ** (attempt - 1))
                        log.warning(
                            "retry %s (attempt %d/%d failed: %s; waiting %.1fs)",
                            target.name,
                            attempt,
                            retries,
                            result.reason,
                            delay,
                        )
                        sleep(delay)
                    continue
                else:
                    elapsed = time.monotonic() - started
                    result.status, result.sha256, result.bytes = "ok", sha, size
                    if expected_sha256 and sha != expected_sha256:
                        result.reason = (
                            "downloaded; checksum differs from manifest (upstream file changed?)"
                        )
                        log.warning("CHANGED %s: %s", target.name, result.reason)
                    else:
                        result.reason = "downloaded"
                    log.info("ok    %s (%.1f KiB, %.1fs)", target.name, size / 1024, elapsed)
                    return result
        finally:
            if own_session and hasattr(http, "close"):
                http.close()
    except Exception as exc:  # noqa: BLE001 - never crash the whole run
        result.reason = f"{type(exc).__name__}: {exc}"

    result.status = "failed"
    log.error("FAIL  %s <- %s (%s)", target.name, url, result.reason)
    return result
