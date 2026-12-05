"""The evaluation lock: the held-out test sets are opened once.

:func:`open_session` writes ``reports/evaluation/TEST_RUN.json`` **before** any test split is
read (status ``started``), so a run that fails after opening the test data still counts as an
opening. A later run is refused with :class:`EvaluationLockError` unless a ``rerun_reason`` is
given; the reason is appended to TEST_RUN.json (and, by the caller, to the CLAUDE.md Decisions
log). Test splits can only be read through :meth:`EvaluationSession.read_test_split`, which
checks the sha256 against the split manifest and records it; models are checked and recorded
with :meth:`EvaluationSession.check_model`.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from shared.utilities.download import sha256_file


class EvaluationLockError(RuntimeError):
    """Raised when the test sets were already opened and no rerun reason is given."""


class IntegrityError(RuntimeError):
    """Raised when a test split or model file does not match its recorded sha256."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def git_state(root: Path) -> dict[str, Any]:
    def run(*args: str) -> str:
        try:
            out = subprocess.run(
                ["git", *args], cwd=root, capture_output=True, text=True, check=True
            )
        except (OSError, subprocess.CalledProcessError):
            return ""
        return out.stdout.strip()

    commit = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"git_commit": commit or None, "git_dirty": bool(status)}


@dataclass
class EvaluationSession:
    lock_path: Path
    root: Path
    record: dict[str, Any]
    run: dict[str, Any] = field(repr=False)
    active: bool = True

    def _write(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.write_text(
            json.dumps(self.record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

    def _rel(self, path: Path) -> str:
        p = Path(path)
        try:
            return p.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return p.as_posix()

    def read_test_split(self, path: Path, expected_sha256: str) -> pd.DataFrame:
        """Read a held-out split after checking its hash against the split manifest."""
        if not self.active:
            raise EvaluationLockError("the evaluation session is closed")
        sha = sha256_file(path)
        if sha != expected_sha256:
            raise IntegrityError(f"{path} does not match its SPLITS.json sha256")
        self.run["test_splits"][self._rel(path)] = sha
        self._write()
        return pd.read_parquet(path)

    def check_model(self, path: Path, expected_sha256: str) -> None:
        sha = sha256_file(path)
        if sha != expected_sha256:
            raise IntegrityError(f"{path} does not match the model_sha256 in its metadata")
        self.run["models"][self._rel(path)] = sha
        self._write()

    def record_file(self, kind: str, path: Path) -> None:
        """Record another input (e.g. the external Pima file) with its hash."""
        self.run.setdefault(kind, {})[self._rel(path)] = sha256_file(path)
        self._write()

    def complete(self, summary: dict[str, Any] | None = None) -> None:
        self.run["status"] = "completed"
        self.run["completed_at"] = _now()
        if summary:
            self.run["summary"] = summary
        self.active = False
        self._write()

    def fail(self, error: str) -> None:
        self.run["status"] = "failed"
        self.run["failed_at"] = _now()
        self.run["error"] = error
        self.active = False
        self._write()


def open_session(
    lock_path: Path,
    plan_path: Path,
    root: Path,
    rerun_reason: str | None = None,
) -> EvaluationSession:
    """Start an evaluation run; refuse a second run without a reason."""
    plan_sha = sha256_file(plan_path)
    state = git_state(root)
    if lock_path.exists():
        record = json.loads(lock_path.read_text(encoding="utf-8"))
        if not (rerun_reason and rerun_reason.strip()):
            first = record["runs"][0]
            raise EvaluationLockError(
                f"the test sets were already opened ({first['started_at']}, status "
                f"{first['status']}); rerunning needs --rerun-reason \"<text>\", which is logged"
            )
    else:
        if rerun_reason:
            raise EvaluationLockError("--rerun-reason given but no earlier run exists")
        record = {
            "plan": Path(plan_path).resolve().relative_to(root.resolve()).as_posix(),
            "note": (
                "Written before any test split is read. A second run is refused unless a rerun "
                "reason is given; reasons are logged here and in CLAUDE.md."
            ),
            "runs": [],
        }
    run = {
        "run": len(record["runs"]) + 1,
        "started_at": _now(),
        "status": "started",
        "plan_sha256": plan_sha,
        **state,
        "rerun_reason": rerun_reason.strip() if rerun_reason else None,
        "test_splits": {},
        "models": {},
    }
    record["runs"].append(run)
    session = EvaluationSession(lock_path=lock_path, root=root, record=record, run=run)
    session._write()
    return session


def log_rerun_decision(claude_md: Path, reason: str, run: int, date: str | None = None) -> None:
    """Append the rerun reason to the Decisions log (end of CLAUDE.md)."""
    day = date or datetime.now(UTC).date().isoformat()
    text = claude_md.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    text += (
        f"- **{day} – Phase 07 test evaluation rerun (run {run}).** Reason: {reason.strip()} "
        "(reports/evaluation/TEST_RUN.json).\n"
    )
    claude_md.write_text(text, encoding="utf-8")


__all__ = [
    "EvaluationLockError",
    "EvaluationSession",
    "IntegrityError",
    "git_state",
    "log_rerun_decision",
    "open_session",
]
