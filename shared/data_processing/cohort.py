"""Apply ordered inclusion rules and keep CONSORT-style exclusion counts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from shared.data_processing.rules import evaluate
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)


@dataclass
class Step:
    name: str
    n_in: int
    n_out: int

    @property
    def excluded(self) -> int:
        return self.n_in - self.n_out


@dataclass
class CohortFlow:
    """Records row counts in/out for every step of a cohort definition."""

    title: str
    n_start: int = 0
    steps: list[Step] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def start(self, df: pd.DataFrame, description: str) -> pd.DataFrame:
        self.n_start = len(df)
        self.notes.insert(0, f"Source: {description} (n = {len(df):,})")
        log.info("[%s] start: %s rows (%s)", self.title, f"{len(df):,}", description)
        return df

    def keep(self, df: pd.DataFrame, mask: pd.Series, name: str) -> pd.DataFrame:
        out = df.loc[mask.reindex(df.index, fill_value=False).astype(bool)]
        step = Step(name, len(df), len(out))
        self.steps.append(step)
        log.info(
            "[%s] %s: %s -> %s (excluded %s)",
            self.title,
            name,
            f"{step.n_in:,}",
            f"{step.n_out:,}",
            f"{step.excluded:,}",
        )
        return out

    def apply_rules(self, df: pd.DataFrame, rules: list[dict[str, Any]]) -> pd.DataFrame:
        for rule in rules:
            df = self.keep(df, evaluate(df, rule), rule.get("name", str(rule)))
        return df

    @property
    def n_final(self) -> int:
        return self.steps[-1].n_out if self.steps else self.n_start

    def to_markdown(self) -> str:
        lines = [f"### {self.title}", ""]
        lines += [f"- {n}" for n in self.notes]
        lines += ["", "| Step | In | Excluded | Remaining |", "|---|---:|---:|---:|"]
        for s in self.steps:
            lines.append(f"| {s.name} | {s.n_in:,} | {s.excluded:,} | {s.n_out:,} |")
        lines += ["", f"**Final cohort: {self.n_final:,}**", ""]
        return "\n".join(lines)
