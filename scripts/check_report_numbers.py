"""Check that the numbers in the README and the final report come from committed result files.

    python scripts/check_report_numbers.py      # README, final report, demo and user guides
    python scripts/check_report_numbers.py docs/other.md      # other documents

A document marks where its numbers come from with HTML comments (invisible when rendered):

    <!-- numbers: reports/evaluation/final_evaluation_report.md, reports/data/a_cohort.md -->
    ... text and tables whose numbers must appear in those files ...
    <!-- numbers: off -->

Inside a marked region every checked number must equal a number in one of the named files at
the precision the document shows: 0.770 matches 0.77024 or "0.770"; 79.8% matches 0.798 or
"79.8%"; 14,913 must appear as 14913 or "14,913". A negative number also matches its absolute
value (differences are reported with either sign convention). Checked numbers are decimals,
percentages, numbers with thousands separators and integers >= 100 except years
(1900-2100). Headings, code, links and HTML comments are skipped. Outside a marked region any
number with 3 or more decimal places is an error: results must carry their source.

Sources are JSON (every numeric value, and numbers inside strings), Markdown, YAML, CSV and
text files (every number in the text). Exit 1 on any unmatched number or missing source.
Research prototype - not for clinical diagnosis.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCS = (
    "README.md",
    "documentation/final_report.md",
    "documentation/demo_guide.md",
    "documentation/user_guide.md",
    "documentation/deployment_render_vercel.md",
)
MARKER = re.compile(r"<!--\s*numbers:\s*(.*?)\s*-->")
NUMBER = re.compile(r"(?<![\w.,])(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?![\w])(\s?%)?")
SOURCE_NUMBER = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:e-?\d+)?")
MAX_DECIMALS = 6


@dataclass
class Finding:
    doc: str
    line: int
    token: str
    reason: str


@dataclass
class Result:
    checked: int = 0
    findings: list[Finding] = field(default_factory=list)


def _numbers_in_text(text: str) -> Iterator[float]:
    for m in SOURCE_NUMBER.finditer(text):
        try:
            yield float(m.group(0).replace(",", ""))
        except ValueError:
            continue


def _json_numbers(obj: object) -> Iterator[float]:
    if isinstance(obj, bool):
        return
    if isinstance(obj, int | float):
        yield float(obj)
    elif isinstance(obj, str):
        yield from _numbers_in_text(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _numbers_in_text(str(k))
            yield from _json_numbers(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _json_numbers(v)


@cache
def source_index(path: Path) -> dict[int, frozenset[str]]:
    """Every number in ``path``, formatted at 0..MAX_DECIMALS decimals."""
    text = path.read_text(encoding="utf-8")
    values = list(_json_numbers(json.loads(text))) if path.suffix == ".json" else []
    values += list(_numbers_in_text(text)) if path.suffix != ".json" else []
    index: dict[int, set[str]] = {d: set() for d in range(MAX_DECIMALS + 1)}
    for v in values:
        for d in index:
            index[d].add(f"{v:.{d}f}")
            index[d].add(f"{abs(v):.{d}f}")
    return {d: frozenset(s) for d, s in index.items()}


def _strip(line: str) -> str:
    """Remove inline code, HTML comments and link targets from a line."""
    line = re.sub(r"`[^`]*`", " ", line)
    line = re.sub(r"<!--.*?-->", " ", line)
    line = re.sub(r"\]\([^)]*\)", "]", line)
    return re.sub(r"https?://\S+", " ", line)


def _is_checked(token: str, percent: bool) -> bool:
    if percent or "." in token or "," in token:
        return True
    value = abs(int(token))
    return value >= 100 and not 1900 <= value <= 2100


def _matches(token: str, percent: bool, sources: Iterable[dict[int, frozenset[str]]]) -> bool:
    plain = token.replace(",", "")
    decimals = len(plain.split(".")[1]) if "." in plain else 0
    value = float(plain)
    wanted = [(decimals, f"{value:.{decimals}f}"), (decimals, f"{abs(value):.{decimals}f}")]
    if percent and decimals + 2 <= MAX_DECIMALS:
        wanted += [(decimals + 2, f"{abs(value) / 100:.{decimals + 2}f}")]
    return any(text in src[d] for src in sources for d, text in wanted if d <= MAX_DECIMALS)


def check_document(doc: Path, root: Path = ROOT) -> Result:
    result = Result()
    rel = doc.relative_to(root).as_posix() if doc.is_relative_to(root) else str(doc)
    sources: list[dict[int, frozenset[str]]] | None = None
    names = ""
    in_code = False
    for n, raw in enumerate(doc.read_text(encoding="utf-8").splitlines(), start=1):
        marker = MARKER.search(raw)
        if marker:
            names = marker.group(1)
            if names.lower() == "off":
                sources = None
            else:
                sources = []
                for name in (s.strip() for s in names.split(",") if s.strip()):
                    path = root / name
                    if not path.is_file():
                        result.findings.append(Finding(rel, n, name, "source file not found"))
                        continue
                    sources.append(source_index(path))
            continue
        if raw.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or raw.lstrip().startswith("#"):
            continue
        for m in NUMBER.finditer(_strip(raw)):
            token, percent = m.group(1), bool(m.group(2))
            if sources is None:
                decimals = len(token.split(".")[1]) if "." in token else 0
                if decimals >= 3:
                    result.findings.append(
                        Finding(rel, n, token, "result-like number outside a numbers region")
                    )
                continue
            if not _is_checked(token, percent):
                continue
            result.checked += 1
            if not _matches(token, percent, sources):
                shown = token + ("%" if percent else "")
                result.findings.append(Finding(rel, n, shown, f"not found in: {names}"))
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("docs", nargs="*", help=f"documents (default: {', '.join(DEFAULT_DOCS)})")
    args = ap.parse_args(argv)
    docs = [Path(d).resolve() for d in args.docs] or [ROOT / d for d in DEFAULT_DOCS]
    failed = 0
    for doc in docs:
        if not doc.is_file():
            print(f"FAIL {doc}: document not found")
            failed += 1
            continue
        res = check_document(doc)
        for f in res.findings:
            print(f"FAIL {f.doc}:{f.line}: {f.token} - {f.reason}")
        failed += len(res.findings)
        status = "ok" if not res.findings else f"{len(res.findings)} problem(s)"
        print(f"{doc.relative_to(ROOT).as_posix()}: {res.checked} numbers checked, {status}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
