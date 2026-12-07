"""Build the readable ICD-9 code list for the assessment form's diagnosis picker.

    python scripts/build_icd9_codes.py            # download (if needed), build, write
    python scripts/build_icd9_codes.py --check    # exit 1 if the committed list is stale

Reads configs/icd9_names.yaml. Downloads the CMS and NCHS ICD-9-CM files into the git-ignored
target_dir (checked against the pinned SHA-256), collects every diag_1/2/3 code of the Module C
TRAIN encounters (validation and test are not read) and writes
modules/hospital_outcome/prediction/icd9_codes.json: code (as in the UCI data), official name,
the name's source and the training group (Phase 03 grouping). Needs the raw UCI file and the
processed TRAIN split. Names only: nothing here changes a model input.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow `python scripts/<name>.py` without installing
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import re  # noqa: E402
import zipfile  # noqa: E402
from typing import Any  # noqa: E402

import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from modules.hospital_outcome.preprocessing.build import (  # noqa: E402
    icd9_group,
    load_encounters,
)
from shared.utilities.download import download_file, sha256_file  # noqa: E402
from shared.utilities.paths import get_project_root  # noqa: E402

CONFIG = Path("configs") / "icd9_names.yaml"


def normalise(code: str) -> str:
    """UCI drops leading zeros ("8" = 008, "10" = 010); the code lists keep them."""
    if code[0] in "VE":
        return code
    whole, _, part = code.partition(".")
    return whole.zfill(3) + ("." + part if part else "")


def cms_names(text: str) -> dict[str, str]:
    """CMS long titles: "25083 Diabetes with ..." -> {"250.83": ...} (billable codes)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        raw, name = line[:5].strip(), line[6:].strip()
        head = 4 if raw.startswith("E") else 3
        code = raw[:head] + ("." + raw[head:] if len(raw) > head else "")
        out[code] = name
    return out


_PAR = re.compile(r"\\par\b")
_DEST = re.compile(r"\{\\\*[^{}]*\}")
_HEX = re.compile(r"\\'([0-9a-fA-F]{2})")
_WORD = re.compile(r"\\[a-zA-Z]+-?\d* ?")
_CODE = r"[0-9]{3}(?:\.[0-9]{1,2})?|V[0-9]{2}(?:\.[0-9]{1,2})?|E[0-9]{3}(?:\.[0-9])?"
_LINE = re.compile(rf"^({_CODE})\t(\S.*)$")
# a few categories are section headings instead: "PLACE OF OCCURRENCE (E849)"
_HEADING = re.compile(rf"^([A-Z][A-Z ,'-]+) \(({_CODE})\)$")


def nchs_titles(rtf: str) -> dict[str, str]:
    """Tabular-list titles: each paragraph "<code>\\tab <title>" -> {code: title}."""
    out: dict[str, str] = {}
    for para in _PAR.split(rtf):
        p = _DEST.sub("", para.replace("\r", "").replace("\n", ""))  # RTF ignores line breaks
        p = _HEX.sub(lambda m: bytes.fromhex(m.group(1)).decode("latin-1"), p)
        p = p.replace("\\tab", "\t")
        p = _WORD.sub("", p).replace("{", "").replace("}", "")
        p = re.sub(r"[ \r\n]+", " ", p).strip()
        p = re.sub(r" ?\t ?", "\t", p)
        m = _LINE.match(p)
        if m and m.group(1) not in out:
            out[m.group(1)] = m.group(2).strip()
            continue
        h = _HEADING.match(p)
        if h and h.group(2) not in out:
            out[h.group(2)] = h.group(1).capitalize()
    return out


def _member(root: Path, cfg: dict[str, Any], key: str) -> str:
    src = cfg["sources"][key]
    target = root / cfg["target_dir"] / src["file"]
    result = download_file(src["url"], target, expected_sha256=src["sha256"], dataset=key)
    if result.status == "failed":
        raise SystemExit(f"{key}: download failed ({result.reason})")
    if sha256_file(target) != src["sha256"]:
        raise SystemExit(f"{key}: SHA-256 differs from {CONFIG.as_posix()}")
    with zipfile.ZipFile(target) as zf:
        return zf.read(src["member"]).decode("latin-1")


def train_codes(root: Path) -> list[str]:
    c = yaml.safe_load((root / "configs" / "module_c.yaml").read_text(encoding="utf-8"))
    raw = load_encounters(root / c["data"]["encounters"], c["data"]["missing_token"])
    train = pd.read_parquet(
        root / c["output"]["processed_dir"] / "train.parquet", columns=["encounter_id"]
    )
    rows = raw[raw["encounter_id"].isin(train["encounter_id"])]
    if len(rows) != len(train):
        raise SystemExit("TRAIN encounter ids not all found in the raw file")
    codes = pd.concat([rows[k] for k in c["icd9_columns"]]).dropna().astype(str).str.strip()
    return sorted(set(codes) - {""}, key=lambda s: (s[0].isalpha(), s[0], normalise(s)))


def build(root: Path) -> dict[str, Any]:
    cfg = yaml.safe_load((root / CONFIG).read_text(encoding="utf-8"))
    c = yaml.safe_load((root / "configs" / "module_c.yaml").read_text(encoding="utf-8"))
    cms = cms_names(_member(root, cfg, "cms"))
    nchs = nchs_titles(_member(root, cfg, "nchs"))
    codes = []
    for code in train_codes(root):
        key = normalise(code)
        if key in cms:
            name, source = cms[key], "cms"
        elif key in nchs:
            name, source = nchs[key], "nchs"
        else:
            raise SystemExit(f"no name for ICD-9 code {code!r}")
        group = icd9_group(code, c["icd9_groups"], c.get("icd9_other", "other"))
        codes.append({"code": code, "name": name, "source": source, "group": group})
    return {
        "generated_by": "scripts/build_icd9_codes.py",
        "about": (
            "ICD-9-CM diagnosis codes of the Module C TRAIN encounters with their official "
            "names (CMS v32 long titles for billable codes, else the NCHS 2011 tabular-list "
            "title) and their training group. Used only to label the form's diagnosis picker."
        ),
        "sources": {
            k: {"label": v["label"], "url": v["url"], "sha256": v["sha256"]}
            for k, v in cfg["sources"].items()
        },
        "codes": codes,
    }


def _render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = get_project_root()
    cfg = yaml.safe_load((root / CONFIG).read_text(encoding="utf-8"))
    out = root / cfg["output"]
    data = build(root)
    text = _render(data)
    if "--check" in args:
        current = out.read_text(encoding="utf-8") if out.exists() else ""
        if current.replace("\r\n", "\n") != text:
            print(f"{cfg['output']} is out of date (run python scripts/build_icd9_codes.py)")
            return 1
        print(f"{cfg['output']} is up to date")
        return 0
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {cfg['output']} ({len(data['codes'])} codes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
