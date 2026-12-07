"""Patient-facing wording (Phase 11 review), checked on every commit.

- No causal or advice language in UI strings, display config or API messages. Allowed
  exceptions are listed in ``ALLOWED`` with their reason. The one advice-like exception is the
  Module A screening recommendation "Consider an HbA1c or fasting glucose test"
  (configs/module_a_training.yaml, decided 2026-12-05): it is kept unchanged on purpose and
  pinned by ``test_lab_test_prompt_is_pinned``.
- Explanation text says "associated with" (shared/explainability/text.py enforces its own
  banned list; its tests cover the generator).
- The research-prototype disclaimer is on the report, in its print view and in batch downloads.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_SRC = ROOT / "frontend" / "src"

FORBIDDEN = [
    r"\bcauses?\b",
    r"\bcaused by\b",
    r"\bbecause of your\b",
    r"\bleads? to\b",
    r"\byou (should|must|need to)\b",
    r"\bwill (develop|get|have)\b",
    r"\bprevents?\b",
    r"\bcures?\b",
    r"\bwe recommend\b",
    r"\brecommend(s|ed|ation)?\b",  # identifiers such as recommend_lab_test do not match
    r"\bconsider\b",
]
LAB_TEST_PROMPT = "Consider an HbA1c or fasting glucose test"
ALLOWED = [  # (substring that makes a hit acceptable, why)
    ("not the cause", "negation in the disclaimer"),
    ("predict whether one will develop", "negation in the Module B disclaimer"),
    ("preventDefault", "DOM API, not text"),
    (
        "an HbA1c or fasting glucose test",
        "EXCEPTION: Module A screening recommendation (recommend_lab_test), pre-registered and "
        "decided 2026-12-05; a prompt to get a lab test, not a diagnosis. Kept unchanged.",
    ),
]


def _sources() -> list[Path]:
    files = [
        p
        for p in FRONTEND_SRC.rglob("*")
        if p.suffix in {".ts", ".tsx"}
        and ".test." not in p.name
        and "test" not in p.relative_to(FRONTEND_SRC).parts[:1]
        and p.name != "schema.d.ts"  # generated from the API examples; checked via the API
    ]
    files += [
        ROOT / "configs" / "feature_display.yaml",
        ROOT / "configs" / "module_a_training.yaml",
        ROOT / "backend" / "app" / "services" / "disclaimer.py",
        *(ROOT / "modules").glob("*/prediction/predictor.py"),
        ROOT / "modules" / "complication_intelligence" / "prediction" / "predictor.py",
    ]
    return sorted(set(files))


def test_no_causal_or_advice_wording() -> None:
    hits = []
    for path in _sources():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for pat in FORBIDDEN:
                if re.search(pat, line, re.IGNORECASE) and not any(ok in line for ok, _ in ALLOWED):
                    hits.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()[:120]}")
    assert not hits, "\n".join(hits)


def test_lab_test_prompt_is_pinned() -> None:
    """The allowlisted screening recommendation exists, verbatim, where the API reads it."""
    cfg = (ROOT / "configs" / "module_a_training.yaml").read_text(encoding="utf-8")
    assert f'display: "{LAB_TEST_PROMPT}"' in cfg
    meta = ROOT / "models" / "module_a" / "undiagnosed_diabetes" / "metadata.json"
    if meta.exists():  # git-ignored; present where the real models are
        flag = json.loads(meta.read_text(encoding="utf-8")).get("flag") or {}
        assert LAB_TEST_PROMPT in json.dumps(flag)


def _texts(node: object) -> list[str]:
    if isinstance(node, dict):
        own = [node["text"]] if isinstance(node.get("text"), str) else []
        return own + [t for v in node.values() for t in _texts(v)]
    if isinstance(node, list):
        return [t for v in node for t in _texts(v)]
    return []


def test_explanation_examples_use_associated_with() -> None:
    examples = ROOT / "backend" / "app" / "schemas" / "example_responses"
    texts = [t for p in examples.glob("*.json") for t in _texts(json.loads(p.read_text("utf-8")))]
    assert texts, "no explanation texts in the API examples"
    for t in texts:
        assert "associated with" in t
        assert "not the cause of any condition" in t
        assert "not for clinical diagnosis" in t.lower()


@pytest.mark.parametrize(
    "needle",
    [
        '<Alert tone="warning" title={BANNER_TEXT} className="no-print">',  # on screen
        "{DEMO_TEXT}",  # printed once below the report header
        "<PrintPageStyle",  # running header and footer of every printed page
    ],
)
def test_report_and_print_view_carry_the_disclaimer(needle: str) -> None:
    report = (FRONTEND_SRC / "pages" / "Report.tsx").read_text(encoding="utf-8")
    assert needle in report
    banner = (FRONTEND_SRC / "components" / "ResearchBanner.tsx").read_text(encoding="utf-8")
    assert "Research prototype — not for clinical diagnosis." in banner


def test_printed_pages_carry_the_disclaimer_in_header_and_footer() -> None:
    css = (FRONTEND_SRC / "lib" / "printPage.ts").read_text(encoding="utf-8")
    assert "export const FOOTER_DISCLAIMER = BANNER_TEXT;" in css
    header = css.split("@top-center")[1].split("}")[0]
    footer = css.split("@bottom-right")[1].split("}")[0]
    assert "cssString(BANNER_TEXT)" in header
    assert "cssString(FOOTER_DISCLAIMER)" in footer


def test_batch_downloads_carry_the_disclaimer() -> None:
    worker = (ROOT / "backend" / "app" / "routers" / "batch.py").read_text(encoding="utf-8")
    assert "notes = [DISCLAIMER" in worker  # XLSX "about" sheet (tests/backend/test_batch.py)
    header = (FRONTEND_SRC / "test" / "fixtures" / "batch_results.csv").read_text("utf-8")
    first = header.splitlines()[0].split(",")
    for col in ("a_disclaimer", "b_disclaimer", "c_disclaimer"):
        assert col in first  # every CSV row repeats each module's disclaimer
