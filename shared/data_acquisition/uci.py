"""Download the UCI Diabetes 130-US Hospitals dataset (diabetic_data.csv + IDS_mapping.csv).

Order of sources for ``diabetic_data.csv``:
1. the full zip linked from the UCI dataset page (original file; also the only source of
   ``IDS_mapping.csv``),
2. ``data.csv`` from UCI static storage (missing values coded as ``NaN`` instead of ``?``),
3. ``ucimlrepo.fetch_ucirepo(id=296)``.
"""

from __future__ import annotations

import re
import zipfile
from functools import partial
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd

from shared.data_acquisition.fallback import write_validated
from shared.data_acquisition.readers import make_validator
from shared.data_acquisition.runner import RunContext, fetch
from shared.data_acquisition.specs import FileSpec, uci_specs
from shared.utilities.download import (
    DownloadResult,
    ValidationError,
    check_existing,
    download_file,
)
from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

MAIN_FILE = "diabetic_data.csv"
MAPPING_FILE = "IDS_mapping.csv"
ZIP_NAME = "_uci_296_download.zip"


def find_zip_url(page_html: str, page_url: str, href_regex: str) -> str | None:
    """Return the absolute URL of the first dataset zip linked from the page."""
    match = re.search(href_regex, page_html)
    return urljoin(page_url, match.group(0)) if match else None


def extract_member(zip_path: Path, basename: str, dest: Path) -> None:
    """Extract the member whose file name is ``basename`` (any folder) to ``dest``."""
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if Path(n).name == basename]
        if not names:
            raise ValidationError(f"{basename} not found in zip")
        with zf.open(names[0]) as src, dest.open("wb") as out:
            while chunk := src.read(1 << 20):
                out.write(chunk)


def _extract_to(zip_path: Path, basename: str, dest: Path) -> None:
    extract_member(zip_path, basename, dest)


def _validate_zip(path: Path) -> None:
    if not zipfile.is_zipfile(path):
        raise ValidationError("not a zip file")


def _from_zip(
    ctx: RunContext,
    specs: dict[str, FileSpec],
    pending: list[str],
    results: dict[str, DownloadResult],
) -> None:
    u = ctx.cfg["uci_readmission"]
    page_url = u["dataset_page"]
    try:
        resp = ctx.http().get(
            page_url,
            timeout=ctx.download_kwargs()["timeout"],
            headers={"User-Agent": ctx.user_agent},
        )
        if int(resp.status_code) != 200:
            raise OSError(f"dataset page returned HTTP {resp.status_code}")
        zip_url = find_zip_url(resp.text, page_url, u["zip_href_regex"])
    except Exception as exc:  # noqa: BLE001
        for f in pending:
            results[f].reason = f"could not read dataset page {page_url}: {exc}"
        return
    if zip_url is None:
        for f in pending:
            results[f].reason = f"no .zip link found on {page_url}"
        return

    zip_path = ctx.root / u["target_dir"] / ZIP_NAME
    zres = download_file(
        zip_url,
        zip_path,
        validator=_validate_zip,
        force=True,
        session=ctx.http(),
        dataset="uci_readmission",
        **ctx.download_kwargs(),
    )
    try:
        if zres.status != "ok":
            for f in pending:
                results[f].url, results[f].reason = zip_url, f"zip download failed: {zres.reason}"
            return
        for f in pending:
            spec = specs[f]
            res = results[f]
            res.url = zip_url
            write_validated(
                spec.abs_path(ctx.root),
                partial(_extract_to, zip_path, f),
                make_validator(spec),
                res,
                source=zip_url,
            )
            if res.status == "ok":
                res.reason = "downloaded (extracted from UCI zip)"
            ctx.record(spec, res)
    finally:
        zip_path.unlink(missing_ok=True)


def _ucimlrepo_writer(dataset_id: int):  # type: ignore[no-untyped-def]
    def _write(part: Path) -> None:
        from ucimlrepo import fetch_ucirepo  # optional dependency

        ds = fetch_ucirepo(id=dataset_id)
        frames = [f for f in (ds.data.ids, ds.data.features, ds.data.targets) if f is not None]
        pd.concat(frames, axis=1).to_csv(part, index=False)

    return _write


def run(ctx: RunContext) -> list[DownloadResult]:
    u = ctx.cfg["uci_readmission"]
    specs = {s.name: s for s in uci_specs(ctx.cfg)}
    results = {
        name: DownloadResult(
            url=s.url,
            target=s.abs_path(ctx.root),
            status="failed",
            dataset=s.dataset,
            required=s.required,
        )
        for name, s in specs.items()
    }

    pending: list[str] = []
    for name, spec in specs.items():
        target = spec.abs_path(ctx.root)
        if target.exists() and not ctx.force:
            ok, reason, sha = check_existing(target, ctx.expected_sha(spec), make_validator(spec))
            if ok:
                r = results[name]
                r.status, r.reason, r.sha256 = "skipped", reason, sha
                r.bytes = target.stat().st_size
                log.info("skip  %s (%s)", name, reason)
                ctx.record(spec, r)
                continue
            log.warning("redo  %s (%s)", name, reason)
        pending.append(name)

    if pending and ctx.dry_run:
        for name in pending:
            results[name].status, results[name].reason = "dry_run", "would download (UCI zip)"
            log.info("plan  %s <- zip linked from %s", name, u["dataset_page"])
        return list(results.values())

    if pending:
        _from_zip(ctx, specs, pending, results)

    main = results[MAIN_FILE]
    if MAIN_FILE in pending and main.status != "ok":
        log.warning("zip route failed for %s (%s); trying data.csv", MAIN_FILE, main.reason)
        prev = main.reason
        fb = fetch(ctx, specs[MAIN_FILE], url=u["fallback_csv_url"])
        if fb.status == "ok":
            fb.reason = "downloaded via fallback data.csv (missing values coded 'NaN', not '?')"
            results[MAIN_FILE] = fb
        else:
            main.reason = f"{prev}; data.csv failed: {fb.reason}"
            log.warning("trying ucimlrepo for %s", MAIN_FILE)
            write_validated(
                specs[MAIN_FILE].abs_path(ctx.root),
                _ucimlrepo_writer(int(u["ucimlrepo_id"])),
                make_validator(specs[MAIN_FILE]),
                main,
                source=f"ucimlrepo.fetch_ucirepo(id={u['ucimlrepo_id']})",
            )
            ctx.record(specs[MAIN_FILE], main)

    for name, res in results.items():
        if res.status == "failed":
            log.error("FAIL  %s (%s)", name, res.reason)
    return list(results.values())
