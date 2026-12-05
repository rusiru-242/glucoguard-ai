"""TRAIN / VALIDATION access for explanations. The held-out test splits are never read.

Paths and hashes come from each model's metadata (``training_data``); a path that matches any
``test`` entry of the split manifest raises, and the file must match the recorded sha256.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from shared.utilities.download import sha256_file

ALLOWED = ("train", "val")


class HeldOutAccessError(RuntimeError):
    """Explanations use TRAIN (background) and VALIDATION (summaries) only."""


class SplitIntegrityError(RuntimeError):
    """A split file no longer matches the hash recorded in the model metadata."""


def _held_out_files(node: Any, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "test" and isinstance(v, dict) and "file" in v:
                out.add(str(v["file"]))
            else:
                _held_out_files(v, out)
    elif isinstance(node, list):
        for v in node:
            _held_out_files(v, out)
    return out


def held_out_paths(meta: dict[str, Any], root: Path) -> set[Path]:
    """Every test-split file named in the model's split manifest (resolved)."""
    manifest_rel = meta.get("training_data", {}).get("splits_manifest")
    if not manifest_rel or not (root / manifest_rel).exists():
        return set()
    manifest = json.loads((root / manifest_rel).read_text(encoding="utf-8"))
    return {(root / f).resolve() for f in _held_out_files(manifest, set())}


def split_path(meta: dict[str, Any], name: str, root: Path) -> Path:
    if name not in ALLOWED:
        raise HeldOutAccessError(f"split {name!r} is not available for explanations: {ALLOWED}")
    entry = meta["training_data"][name]
    path = (root / entry["file"]).resolve()
    if path in held_out_paths(meta, root):
        raise HeldOutAccessError(f"{entry['file']} is a held-out test split")
    return path


def load_split(
    meta: dict[str, Any], name: str, root: Path, verify_hash: bool = True
) -> pd.DataFrame:
    """Labelled rows of the model's TRAIN or VALIDATION split, as used in training."""
    path = split_path(meta, name, root)
    entry = meta["training_data"][name]
    if verify_hash and entry.get("sha256") and sha256_file(path) != entry["sha256"]:
        raise SplitIntegrityError(f"{entry['file']} does not match the model metadata sha256")
    df = pd.read_parquet(path)
    label = meta["label"]
    if label in df.columns:
        df = df.loc[df[label].notna()]
    return df.reset_index(drop=True)


__all__ = [
    "SplitIntegrityError",
    "HeldOutAccessError",
    "load_split",
    "split_path",
    "held_out_paths",
]
