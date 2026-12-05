"""Subgroup flag rule and the evaluation lock (test sets opened once)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from shared.evaluation.lock import (
    EvaluationLockError,
    IntegrityError,
    log_rerun_decision,
    open_session,
)
from shared.evaluation.subgroups import subgroup_table
from shared.utilities.download import sha256_file


def test_subgroup_flag_needs_gap_and_enough_positives() -> None:
    rng = np.random.default_rng(0)
    n = 3000
    group = np.array(["a"] * 1000 + ["b"] * 1000 + ["c"] * 1000)
    x = rng.normal(size=n)
    y = (rng.random(n) < 1 / (1 + np.exp(-2 * x))).astype(int)
    p = 1 / (1 + np.exp(-2 * x))
    p[group == "b"] = rng.random(1000)  # no signal in b (many positives)
    small = np.flatnonzero(group == "c")[:960]
    y[small] = 0  # c: few positives
    p[group == "c"] = rng.random(1000)
    rows = {r["group"]: r for r in subgroup_table(y, p, group, "g", 0.5, 0.85, 0.05, 30)}
    assert not rows["a"]["flagged"]
    assert rows["b"]["below_gap"] and rows["b"]["flagged"]
    assert rows["c"]["below_gap"] and rows["c"]["too_few_positives"] and not rows["c"]["flagged"]
    assert sum(r["n"] for r in rows.values()) == n


def test_subgroup_missing_values_are_their_own_group() -> None:
    y = np.array([0, 1, 0, 1])
    p = np.array([0.1, 0.9, 0.2, 0.8])
    rows = subgroup_table(y, p, pd.Series(["x", None, "x", None]), "v", 0.5, 1.0, 0.05, 30)
    assert {r["group"] for r in rows} == {"x", "Missing"}


@pytest.fixture()
def setup(tmp_path: Path) -> tuple[Path, Path, Path, str]:
    plan = tmp_path / "plan.yaml"
    plan.write_text("plan_version: 1\n", encoding="utf-8")
    split = tmp_path / "test.parquet"
    pd.DataFrame({"a": [1, 2]}).to_parquet(split)
    return tmp_path, plan, split, sha256_file(split)


def test_first_run_writes_lock_before_reading_and_second_run_is_refused(setup) -> None:
    root, plan, split, sha = setup
    lock = root / "reports" / "TEST_RUN.json"
    s = open_session(lock, plan, root)
    rec = json.loads(lock.read_text(encoding="utf-8"))
    assert rec["runs"][0]["status"] == "started" and rec["runs"][0]["test_splits"] == {}
    assert rec["runs"][0]["plan_sha256"] == sha256_file(plan)
    df = s.read_test_split(split, sha)
    assert len(df) == 2
    s.complete({"ok": True})
    rec = json.loads(lock.read_text(encoding="utf-8"))
    assert rec["runs"][0]["status"] == "completed"
    assert rec["runs"][0]["test_splits"] == {"test.parquet": sha}
    with pytest.raises(EvaluationLockError, match="rerun-reason"):
        open_session(lock, plan, root)
    with pytest.raises(EvaluationLockError):
        open_session(lock, plan, root, rerun_reason="   ")


def test_rerun_with_reason_is_appended(setup) -> None:
    root, plan, split, sha = setup
    lock = root / "TEST_RUN.json"
    open_session(lock, plan, root).complete()
    s2 = open_session(lock, plan, root, rerun_reason="fix a crash in figure export")
    s2.complete()
    runs = json.loads(lock.read_text(encoding="utf-8"))["runs"]
    assert [r["run"] for r in runs] == [1, 2]
    assert runs[1]["rerun_reason"] == "fix a crash in figure export"


def test_failed_run_still_counts_as_an_opening(setup) -> None:
    root, plan, split, sha = setup
    lock = root / "TEST_RUN.json"
    s = open_session(lock, plan, root)
    s.read_test_split(split, sha)
    s.fail("boom")
    with pytest.raises(EvaluationLockError):
        open_session(lock, plan, root)


def test_reason_without_earlier_run_is_refused(setup) -> None:
    root, plan, _, _ = setup
    with pytest.raises(EvaluationLockError, match="no earlier run"):
        open_session(root / "TEST_RUN.json", plan, root, rerun_reason="x")


def test_hash_mismatch_and_closed_session(setup) -> None:
    root, plan, split, sha = setup
    s = open_session(root / "TEST_RUN.json", plan, root)
    with pytest.raises(IntegrityError):
        s.read_test_split(split, "0" * 64)
    with pytest.raises(IntegrityError):
        s.check_model(split, "0" * 64)
    s.complete()
    from shared.evaluation.lock import EvaluationLockError as E

    with pytest.raises(E, match="closed"):
        s.read_test_split(split, sha)


def test_rerun_reason_is_logged_in_claude_md(tmp_path: Path) -> None:
    md = tmp_path / "CLAUDE.md"
    md.write_text("## Decisions log\n- old entry", encoding="utf-8")
    log_rerun_decision(md, "figure export crashed", run=2, date="2026-12-06")
    text = md.read_text(encoding="utf-8")
    assert text.endswith(
        "- **2026-12-06 – Phase 07 test evaluation rerun (run 2).** Reason: figure export "
        "crashed (reports/evaluation/TEST_RUN.json).\n"
    )
    assert "- old entry\n" in text
