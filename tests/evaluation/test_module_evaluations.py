"""End-to-end Phase 07 module evaluations on SYNTHETIC projects (never the real test sets).

Each module's synthetic project is built and trained with the Phase 04-06 test helpers (tiny
budgets), then evaluated through an evaluation session exactly as scripts/evaluate_all.py does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from shared.evaluation.evaluate import load_plan
from shared.evaluation.lock import open_session
from shared.evaluation.model_eval import ReproductionError
from shared.utilities.download import sha256_file


@pytest.fixture(scope="module")
def plan() -> dict[str, Any]:
    p = load_plan()
    p["bootstrap"]["n"] = 30
    return p


def _session(root: Path) -> Any:
    plan_file = root / "plan.yaml"
    plan_file.write_text("synthetic: true\n", encoding="utf-8")
    return open_session(root / "reports" / "evaluation" / "TEST_RUN.json", plan_file, root)


def _rewrite(root: Path, manifest_path: Path, entry: dict[str, Any], df: pd.DataFrame) -> None:
    path = root / entry["file"]
    df.to_parquet(path, index=False)
    entry["sha256"] = sha256_file(path)


# --------------------------------------------------------------------------- Module A
@pytest.fixture(scope="module")
def project_a(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    from modules.early_detection.training.report import write_report
    from modules.early_detection.training.train import train_all
    from tests.module_a.conftest import make_project, small_training_config

    root = make_project(tmp_path_factory.mktemp("eval_a"))
    mpath = root / "datasets" / "early_detection" / "SPLITS.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    test_entry = manifest["splits"]["test"]
    test = pd.read_parquet(root / test_entry["file"])
    fasting = test["LBXGLU"].notna()
    test["elevated_risk_fpg"] = pd.Series(
        np.where(fasting, (test["LBXGH"] >= 5.7) | (test["LBXGLU"] >= 100), np.nan)
    ).astype("Float64")
    test["undiagnosed_diabetes_fpg"] = pd.Series(
        np.where(fasting, (test["LBXGH"] >= 6.5) | (test["LBXGLU"] >= 126), np.nan)
    ).astype("Float64")
    _rewrite(root, mpath, test_entry, test)
    rng = np.random.default_rng(5)
    pima = pd.DataFrame(
        {
            "RIDAGEYR": rng.integers(21, 70, 120).astype(float),
            "BMXBMI": rng.normal(32, 6, 120),
            "dbp_mean": rng.normal(72, 10, 120),
        }
    )
    pima.loc[:4, "BMXBMI"] = np.nan  # incomplete rows are dropped
    pima["Outcome"] = (
        rng.random(120) < 1 / (1 + np.exp(-(pima["BMXBMI"].fillna(32) - 32) / 4))
    ).astype(int)
    ppath = root / "datasets" / "early_detection" / "processed" / "pima_check.parquet"
    pima.to_parquet(ppath, index=False)
    manifest["external"] = {"pima_check": {"file": ppath.relative_to(root).as_posix(),
                                           "sha256": sha256_file(ppath)}}  # fmt: skip
    mpath.write_text(json.dumps(manifest), encoding="utf-8")
    cfg = small_training_config()
    results = train_all(cfg, root)
    write_report(results, cfg, root)
    return root, cfg


@pytest.fixture(scope="module")
def eval_a(project_a: tuple[Path, dict[str, Any]], plan: dict) -> dict[str, Any]:
    from modules.early_detection.evaluation.evaluate import evaluate_module_a

    root, cfg = project_a
    session = _session(root)
    res = evaluate_module_a(plan, root, session, cfg)
    session.complete()
    return res


def test_module_a_evaluation(
    project_a: tuple[Path, dict[str, Any]], eval_a: dict[str, Any]
) -> None:
    root, _ = project_a
    res = eval_a
    assert set(res["models"]) == {"elevated_risk", "undiagnosed_diabetes"}
    m = res["models"]["elevated_risk"]
    assert m["validation_reproduced"]["reproduced"]
    meta = json.loads((root / "models/module_a/elevated_risk/metadata.json").read_text())
    assert m["thresholds"]["primary"] == meta["threshold"]["value"]  # stored, unchanged
    assert m["test"]["n"] == 200 and set(m["val_vs_test"]["metrics"]) >= {"roc_auc", "ppv"}
    assert {r["variable"] for r in m["subgroups"]} == {"RIAGENDR", "age_group", "RIDRETH3",
                                                        "bp_method"}  # fmt: skip
    assert m["test_notes"]["mexican_american"]
    assert m["survey_weighted"]["weighted"]["roc_auc"] > 0
    assert m["fpg_sensitivity"]["label"] == "elevated_risk_fpg"
    sec = m["secondary"]
    assert len(sec["candidates"]) == 4 and sec["candidates"][meta["model_type"]]["selected"]
    assert all(c["validation"]["reproduced"] for c in sec["candidates"].values())
    assert sec["paired_vs_best_alternative"]["alternative"] != meta["model_type"]
    pima = res["extras"]["pima_check"]
    assert pima["pima_complete_cases"] == 115
    assert set(pima["models"]) == {"elevated_risk", "undiagnosed_diabetes"}
    assert {r["split"] for r in res["extras"]["bp_method"]} == {"train", "test"}
    run = json.loads((root / "reports/evaluation/TEST_RUN.json").read_text())["runs"][0]
    assert list(run["test_splits"]) == ["datasets/early_detection/processed/test.parquet"]
    assert len(run["models"]) == 2 and run["external_files"]


def test_module_a_refuses_a_model_that_does_not_reproduce(
    project_a: tuple[Path, dict[str, Any]], plan: dict, tmp_path: Path
) -> None:
    import shutil

    from modules.early_detection.evaluation.evaluate import evaluate_module_a

    src, cfg = project_a
    root = tmp_path / "copy"
    shutil.copytree(src, root, ignore=shutil.ignore_patterns("TEST_RUN.json"))
    mfile = root / "models/module_a/elevated_risk/metadata.json"
    meta = json.loads(mfile.read_text())
    meta["validation_metrics"]["val"]["roc_auc"] += 0.01
    mfile.write_text(json.dumps(meta))
    with pytest.raises(ReproductionError):
        evaluate_module_a(plan, root, _session(root), cfg)


# --------------------------------------------------------------------------- Module B
@pytest.fixture(scope="module")
def project_b(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    from modules.complication_intelligence.cardiovascular.survival.train import train_survival
    from modules.complication_intelligence.training.report import write_report
    from modules.complication_intelligence.training.train import train_classifiers
    from tests.module_b.conftest import make_project, small_config

    root = make_project(tmp_path_factory.mktemp("eval_b"))
    cfg = small_config()
    results = train_classifiers(cfg, root)
    survival = train_survival(cfg, root)
    write_report(results, survival, cfg, root, png=False)
    return root, cfg


@pytest.fixture(scope="module")
def eval_b(project_b: tuple[Path, dict[str, Any]], plan: dict) -> dict[str, Any]:
    from modules.complication_intelligence.evaluation.evaluate import evaluate_module_b

    root, cfg = project_b
    session = _session(root)
    res = evaluate_module_b(plan, root, session, cfg)
    session.complete()
    return res


def test_module_b_evaluation(
    project_b: tuple[Path, dict[str, Any]], eval_b: dict[str, Any]
) -> None:
    root, _ = project_b
    res = eval_b
    assert set(res["models"]) == {"kidney_reduced", "kidney", "cardiovascular", "eye",
                                  "neuropathy"}  # fmt: skip
    k = res["models"]["kidney_reduced"]
    assert k["role"] == "primary_kidney" and k["validation_reproduced"]["reproduced"]
    assert "LBXSBU" not in k["features"] and "LBXSUA" not in k["features"]
    assert res["models"]["neuropathy"]["race_column"] == "RIDRETH1"
    assert len(k["secondary"]["candidates"]) == 3
    v = res["no_bp_variants"]["kidney_reduced_no_bp"]
    assert v["parent"] == "kidney_reduced"
    assert not {"sbp_mean", "dbp_mean", "hypertension"} & set(v["features"])
    assert "roc_auc" in v["paired_parent_minus_variant"]["difference"]
    shift = res["extras"]["bp_method_shift"]["datasets"]["kidney"]["variables"]["sbp_mean"]
    assert set(shift) == {"train", "test"}
    surv = res["extras"]["survival_exploratory"]
    assert surv["status"].startswith("EXPLORATORY") and surv["events"] >= 0
    run = json.loads((root / "reports/evaluation/TEST_RUN.json").read_text())["runs"][0]
    assert len(run["test_splits"]) == 5  # kidney, cardiovascular, eye, neuropathy, survival


# --------------------------------------------------------------------------- Module C
@pytest.fixture(scope="module")
def project_c(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    from modules.hospital_outcome.training.report import write_report
    from modules.hospital_outcome.training.train import train_all
    from tests.module_c.conftest import make_project, small_config

    root = make_project(tmp_path_factory.mktemp("eval_c"))
    cfg = small_config()
    r = train_all(cfg, root)
    write_report(r, cfg, root, png=False)
    return root, cfg


@pytest.fixture(scope="module")
def eval_c(project_c: tuple[Path, dict[str, Any]], plan: dict) -> dict[str, Any]:
    from modules.hospital_outcome.evaluation.evaluate import evaluate_module_c

    root, cfg = project_c
    session = _session(root)
    res = evaluate_module_c(plan, root, session, cfg)
    session.complete()
    return res


def test_module_c_evaluation(
    project_c: tuple[Path, dict[str, Any]], eval_c: dict[str, Any]
) -> None:
    root, _ = project_c
    res = eval_c
    m = res["models"]["readmit_30d"]
    meta = json.loads((root / "models/module_c/readmit_30d/metadata.json").read_text())
    assert m["thresholds"] == {
        k: meta["operating_points"][k]["threshold"] for k in ("primary", "capacity")
    }
    ops = m["test"]["operating_points"]
    assert set(ops) == {"primary", "capacity"} and "lift" in ops["capacity"]
    assert m["test"]["groups"] == res["test_split"]["patients"]
    tiers = m["tiers"]["test"]
    assert [t["tier"] for t in tiers] == ["lower", "average", "high"]
    assert sum(t["n"] for t in tiers) == m["test"]["n"]
    assert {r["variable"] for r in m["subgroups"]} == {"age_band", "gender", "race",
                                                        "admission_type"}  # fmt: skip
    assert len(m["secondary"]["candidates"]) == 5
    assert m["secondary"]["paired_vs_best_alternative"] is not None


# --------------------------------------------------------------------------- outputs
def test_outputs_report_cards_dashboard_and_figures(
    eval_a: dict[str, Any],
    eval_b: dict[str, Any],
    eval_c: dict[str, Any],
    project_b: tuple[Path, dict[str, Any]],
    tmp_path: Path,
) -> None:
    from scripts.evaluate_all import write_outputs
    from shared.evaluation.dashboard import SCHEMA_VERSION

    results = {
        "A": eval_a,
        "B": eval_b,
        "C": eval_c,
        "run": {"run": 1, "status": "completed", "started_at": "t", "git_commit": "abc",
                "git_dirty": False, "plan": "configs/evaluation_plan.yaml",
                "plan_sha256": "f" * 64},
    }  # fmt: skip
    figures = write_outputs(results, tmp_path, png=False, root=project_b[0])
    report = (tmp_path / "final_evaluation_report.md").read_text(encoding="utf-8")
    assert report.startswith("# GlucoGuard AI - Phase 07 final test evaluation")
    assert "not a clinical diagnosis tool" in report
    assert report.count("What this does and does not show") == 3
    assert report.index("## Headline results") < report.index("## Summary")
    head = report.split("## Headline results")[1].split("## Summary")[0]
    assert "`module_b.kidney_reduced`" in head and "`module_b.kidney`" not in head
    assert "capacity threshold" in head and head.count("*What it does not mean:*") == 7
    assert "## Deviations from the pre-registered plan" in report
    assert "No 5-year survival calibration" in report
    for mid in ("module_a.elevated_risk", "module_b.kidney_reduced", "module_c.readmit_30d",
                "module_b.cardiovascular_no_bp"):  # fmt: skip
        assert f"`{mid}`" in report
        assert len(figures[mid]) == 4  # HTML only with png=False
    cards = sorted(p.name for p in (tmp_path / "model_cards").iterdir())
    assert len(cards) == 8 and "module_b.kidney_reduced.md" in cards  # selected models only
    card = (tmp_path / "model_cards" / "module_c.readmit_30d.md").read_text(encoding="utf-8")
    for heading in ("## Intended use", "## Not intended for", "## Data", "## Metrics",
                    "## Subgroups", "## Limitations", "## Ethical considerations"):  # fmt: skip
        assert heading in card
    assert "Research prototype - not for clinical diagnosis." in card
    index = json.loads((tmp_path / "dashboard" / "index.json").read_text(encoding="utf-8"))
    assert index["schema_version"] == SCHEMA_VERSION and len(index["models"]) == 10
    one = json.loads((tmp_path / "dashboard" / "module_c.readmit_30d.json").read_text())
    assert set(one["confusion_matrices"]) == {"primary", "capacity"}
    assert {"roc", "pr", "calibration", "decision_curve"} <= set(one["curves"])
    assert one["tiers"]["test"][1]["name"] == "Average risk"
    full = json.loads((tmp_path / "test_results.json").read_text(encoding="utf-8"))
    assert set(full) == {"A", "B", "C", "run"}
    assert "NaN" not in (tmp_path / "test_results.json").read_text(encoding="utf-8")


def test_script_refuses_a_second_run_without_reason(tmp_path: Path) -> None:
    from shared.evaluation.lock import EvaluationLockError

    plan_file = tmp_path / "plan.yaml"
    plan_file.write_text("x: 1" + chr(10), encoding="utf-8")
    lock = tmp_path / "TEST_RUN.json"
    open_session(lock, plan_file, tmp_path).complete()
    with pytest.raises(EvaluationLockError):
        open_session(lock, plan_file, tmp_path)


def test_deviations_section_counts_rows_removed_from_manifest(tmp_path: Path) -> None:
    from shared.evaluation.report import deviations_section

    manifest = {"complications": {"cardiovascular_survival": {
        "labels": ["cv_death"],
        "splits": {"test": {"rows": 832, "positives": {"cv_death": 13}}},
    }}}  # fmt: skip
    (tmp_path / "datasets" / "complications").mkdir(parents=True)
    (tmp_path / "datasets" / "complications" / "SPLITS.json").write_text(json.dumps(manifest))
    fu = {"median": 24.0, "q25": 17.0, "q75": 30.0}
    hba1c = {"mean": 5.5, "share_ge_5_7": 0.3, "share_ge_6_5": 0.03}
    results = {
        "A": {"extras": {"hba1c_instrument": {"validation": hba1c, "test": hba1c}}},
        "B": {"extras": {"survival_exploratory": {"n": 830, "events": 12,
                                                  "followup_months": fu}}},
    }  # fmt: skip
    text = " ".join(deviations_section(results, tmp_path))
    assert "12 cardiovascular deaths, not 13" in text
    assert "2 rows with zero or missing follow-up" in text and "1 of them a death" in text
    assert "HbA1c instrument period not identifiable" in text
    assert "60-month horizon" in text
    assert deviations_section({}, tmp_path) == []
