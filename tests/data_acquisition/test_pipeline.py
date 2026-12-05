"""End-to-end download -> verify -> manifest flow on a tmp project, no network."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from shared.data_acquisition import linked_mortality, nhanes, pima, uci
from shared.data_acquisition.report import (
    download_exit_code,
    download_summary,
    failure_report,
)
from shared.data_acquisition.runner import RunContext
from shared.data_acquisition.specs import dataset_labels
from shared.data_acquisition.verify import verify_all, verify_exit_code, verify_report
from tests.fakes import FakeResponse, FakeSession

ZIP_URL = "https://uci.test/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip"
DIABETIC = b"encounter_id,patient_nbr,readmitted\n1,10,NO\n2,10,<30\n"


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _session(fx: dict[str, bytes], *, uci_zip: bool = True) -> FakeSession:
    s = FakeSession()
    s.add("https://cdc.test/2011/DEMO_G.xpt", FakeResponse(200, fx["xpt"]))
    s.add("https://cdc.test/1999/LEXPN.xpt", FakeResponse(200, fx["html"]))  # CDC error page
    s.add("https://ftp.test/lmf/R_ReadInProgramAllSurveys.R", FakeResponse(200, fx["r_program"]))
    s.add(
        "https://ftp.test/lmf/NHANES_2011_2012_MORT_2019_PUBLIC.dat", FakeResponse(200, fx["lmf"])
    )
    s.add("https://uci.test/dataset/296", FakeResponse(200, fx["page"]))
    if uci_zip:
        s.add(
            ZIP_URL,
            FakeResponse(
                200,
                _zip(
                    {
                        "diabetic_data/diabetic_data.csv": DIABETIC,
                        "diabetic_data/IDS_mapping.csv": fx["ids"],
                    }
                ),
            ),
        )
    s.add("https://uci.test/static/public/296/data.csv", FakeResponse(200, DIABETIC))
    s.add("https://pima.test/diabetes.csv", FakeResponse(200, fx["pima"]))
    return s


def _run_all(ctx: RunContext) -> list:
    out: list = []
    for runner in (nhanes.run, linked_mortality.run, uci.run, pima.run):
        out += runner(ctx)
    return out


def _manifest(root: Path, module: str) -> dict[str, Any]:
    data = json.loads((root / "datasets" / module / "MANIFEST.json").read_text("utf-8"))
    return {e["file"]: e for e in data["files"]}


def test_full_run_then_idempotent_rerun(
    tmp_path: Path, mini_cfg: dict, fixture_bytes: dict
) -> None:
    session = _session(fixture_bytes)
    ctx = RunContext(cfg=mini_cfg, root=tmp_path, session=session)
    results = _run_all(ctx)
    by_name = {r.target.name: r for r in results}

    for name in (
        "DEMO_G.xpt",
        "R_ReadInProgramAllSurveys.R",
        "NHANES_2011_2012_MORT_2019_PUBLIC.dat",
        "diabetic_data.csv",
        "IDS_mapping.csv",
        "diabetes.csv",
    ):
        assert by_name[name].status == "ok", (name, by_name[name].reason)
    # Optional neuropathy file got an HTML page: failed, but run continues and exit code is 0.
    assert by_name["LEXPN.xpt"].status == "failed"
    assert not by_name["LEXPN.xpt"].required
    assert download_exit_code(results) == 0
    assert by_name["diabetic_data.csv"].url == ZIP_URL
    assert not list(tmp_path.rglob("*.part")) and not list(tmp_path.rglob("*.zip"))

    # Downloads recorded provenance in the manifests.
    ed = _manifest(tmp_path, "early_detection")
    demo = ed["datasets/early_detection/raw/nhanes/2011-2012/DEMO_G.xpt"]
    assert demo["url"] == "https://cdc.test/2011/DEMO_G.xpt"
    assert len(demo["sha256"]) == 64 and demo["bytes"] == len(fixture_bytes["xpt"])

    # Verify adds row/col counts read from the files.
    records = verify_all(mini_cfg, tmp_path)
    assert verify_exit_code(records) == 0
    ed = _manifest(tmp_path, "early_detection")
    demo = ed["datasets/early_detection/raw/nhanes/2011-2012/DEMO_G.xpt"]
    assert (demo["rows"], demo["cols"], demo["valid"]) == (3, 2, True)
    lmf = _manifest(tmp_path, "complications")[
        "datasets/complications/raw/linked_mortality/NHANES_2011_2012_MORT_2019_PUBLIC.dat"
    ]
    assert (lmf["rows"], lmf["cols"]) == (3, 8)
    report = verify_report(records, mini_cfg)
    assert "MISSING" in report and "LEXPN.xpt" in report

    # Second run: everything already valid is skipped by checksum without network access.
    session2 = _session(fixture_bytes)
    ctx2 = RunContext(cfg=mini_cfg, root=tmp_path, session=session2)
    results2 = _run_all(ctx2)
    statuses = {r.target.name: r.status for r in results2}
    assert statuses.pop("LEXPN.xpt") == "failed"
    assert set(statuses.values()) == {"skipped"}
    assert set(session2.urls()) == {"https://cdc.test/1999/LEXPN.xpt"}  # only the retried failure
    assert all("checksum matches" in r.reason for r in results2 if r.status == "skipped")


def test_uci_falls_back_to_data_csv_and_reports_mapping_failure(
    tmp_path: Path, mini_cfg: dict, fixture_bytes: dict
) -> None:
    ctx = RunContext(cfg=mini_cfg, root=tmp_path, session=_session(fixture_bytes, uci_zip=False))
    results = {r.target.name: r for r in uci.run(ctx)}
    assert results["diabetic_data.csv"].status == "ok"
    assert "data.csv" in results["diabetic_data.csv"].reason
    mapping = results["IDS_mapping.csv"]
    assert mapping.status == "failed" and mapping.required
    assert download_exit_code(list(results.values())) == 1
    text = failure_report(list(results.values()), tmp_path)
    assert "datasets/readmission/raw/uci_130/IDS_mapping.csv" in text
    assert "URL:" in text and "extract IDS_mapping.csv" in text


def test_required_failure_sets_exit_code_and_lists_url(
    tmp_path: Path, mini_cfg: dict, fixture_bytes: dict
) -> None:
    session = FakeSession().add(
        "https://cdc.test/1999/LEXPN.xpt", FakeResponse(200, fixture_bytes["xpt"])
    )
    ctx = RunContext(cfg=mini_cfg, root=tmp_path, session=session)
    results = nhanes.run(ctx)
    demo = next(r for r in results if r.target.name == "DEMO_G.xpt")
    assert demo.status == "failed" and demo.required
    assert download_exit_code(results) == 1
    text = failure_report(results, tmp_path)
    assert "[REQUIRED] datasets/early_detection/raw/nhanes/2011-2012/DEMO_G.xpt" in text
    assert "https://cdc.test/2011/DEMO_G.xpt" in text
    table = download_summary(results, dataset_labels(mini_cfg))
    assert "NHANES mini" in table and "Neuropathy mini (optional)" in table


def test_dry_run_makes_no_requests_and_writes_nothing(tmp_path: Path, mini_cfg: dict) -> None:
    session = FakeSession()
    ctx = RunContext(cfg=mini_cfg, root=tmp_path, session=session, dry_run=True)
    results = _run_all(ctx)
    assert {r.status for r in results} == {"dry_run"}
    assert session.calls == []
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_verify_keeps_manifest_entries_for_missing_files(tmp_path: Path, mini_cfg: dict) -> None:
    mf = tmp_path / "datasets" / "readmission" / "MANIFEST.json"
    mf.parent.mkdir(parents=True)
    entry = {
        "file": "datasets/readmission/raw/uci_130/diabetic_data.csv",
        "sha256": "ab" * 32,
        "url": "https://uci.test/x.zip",
        "rows": 2,
    }
    mf.write_text(json.dumps({"module": "readmission", "files": [entry]}), encoding="utf-8")
    records = verify_all(mini_cfg, tmp_path)
    assert verify_exit_code(records) == 1  # required files are missing locally
    kept = _manifest(tmp_path, "readmission")[str(entry["file"])]
    assert kept["sha256"] == entry["sha256"]
