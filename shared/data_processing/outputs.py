"""Write processed splits, SPLITS.json manifests and markdown report tables."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from shared.utilities.download import sha256_file


def write_parquet(df: pd.DataFrame, path: Path) -> str:
    """Write ``df`` deterministically (no index) and return its sha256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.reset_index(drop=True).to_parquet(path, index=False, engine="pyarrow", compression="snappy")
    return sha256_file(path)


def split_entry(
    df: pd.DataFrame,
    path: Path,
    root: Path,
    labels: Sequence[str],
    sha: str,
    cycle_col: str | None = "cycle",
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "file": path.resolve().relative_to(root.resolve()).as_posix(),
        "rows": int(len(df)),
        "labelled": {lab: int(df[lab].notna().sum()) for lab in labels},
        "positives": {
            lab: int(pd.to_numeric(df[lab], errors="coerce").fillna(0).sum()) for lab in labels
        },
    }
    if cycle_col and cycle_col in df.columns:
        entry["cycles"] = sorted(str(c) for c in df[cycle_col].dropna().unique())
    entry["sha256"] = sha
    return entry


def write_splits(
    splits: dict[str, pd.DataFrame],
    out_dir: Path,
    root: Path,
    labels: Sequence[str],
    cycle_col: str | None = "cycle",
) -> dict[str, Any]:
    """Write ``{train,val,test}.parquet`` and return their manifest entries."""
    entries = {}
    for name, df in splits.items():
        path = out_dir / f"{name}.parquet"
        sha = write_parquet(df, path)
        entries[name] = split_entry(df, path, root, labels, sha, cycle_col)
    return entries


def save_json(path: Path, payload: dict[str, Any]) -> None:
    """Stable JSON (sorted keys, LF); file untouched if content is unchanged."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8", newline="\n")


def save_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------------------------
# Markdown helpers
# ---------------------------------------------------------------------------------------------
def md_table(
    headers: Sequence[str], rows: Sequence[Sequence[Any]], align: Sequence[str] | None = None
) -> str:
    align = align or ["---"] + ["---:"] * (len(headers) - 1)
    out = ["| " + " | ".join(map(str, headers)) + " |", "|" + "|".join(align) + "|"]
    out += ["| " + " | ".join(map(str, r)) + " |" for r in rows]
    return "\n".join(out)


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def missingness_by_group(df: pd.DataFrame, columns: Sequence[str], by: str | None) -> str:
    """Share missing per column (rows) and group (columns)."""
    if by is None or by not in df.columns:
        rows = [[c, pct(df[c].isna().mean())] for c in columns if c in df.columns]
        return md_table(["variable", "missing"], rows)
    groups = sorted(df[by].dropna().unique())
    rows = []
    for c in columns:
        if c not in df.columns:
            continue
        rows.append(
            [c]
            + [pct(df.loc[df[by] == g, c].isna().mean()) for g in groups]
            + [pct(df[c].isna().mean())]
        )
    return md_table(["variable", *map(str, groups), "all"], rows)


def class_balance(splits: dict[str, pd.DataFrame], labels: Sequence[str]) -> str:
    rows = []
    for lab in labels:
        for name, df in splits.items():
            y = pd.to_numeric(df[lab], errors="coerce")
            n, pos = int(y.notna().sum()), int(y.fillna(0).sum())
            rows.append([lab, name, f"{n:,}", f"{pos:,}", pct(pos / n) if n else "-"])
    return md_table(["label", "split", "n", "positives", "prevalence"], rows)


def prevalence_by_group(df: pd.DataFrame, labels: Sequence[str], by: str) -> str:
    groups = sorted(df[by].dropna().unique())
    rows = []
    for lab in labels:
        y = pd.to_numeric(df[lab], errors="coerce")
        cells = []
        for g in groups:
            yg = y[df[by] == g]
            cells.append(f"{pct(yg.mean())} ({int(yg.sum()):,}/{int(yg.notna().sum()):,})")
        rows.append([lab, *cells])
    return md_table(["label", *map(str, groups)], rows)
