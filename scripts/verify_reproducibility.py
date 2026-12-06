"""Verify that the pipeline reproduces the committed results (Phase 11).

    python scripts/verify_reproducibility.py            # all three stages
    python scripts/verify_reproducibility.py --skip-train

Works in a scratch copy (GLUCOGUARD_ROOT points there), so models/, datasets/ and reports/ of
this checkout are never written. Needs the raw downloads (scripts/download_all.py) and, for
stages 2 and 3, the trained models.

1. Rebuild every processed dataset from the raw files (scripts/build_datasets.py) and compare
   the three SPLITS.json manifests with the committed ones (they hold every split's SHA-256).
2. Retrain ONE model per module with its pre-registered config: Module A elevated_risk
   (logistic regression only), Module B cardiovascular (every candidate: logistic regression,
   LightGBM, XGBoost) and Module C readmit_30d (random forest only; the other four candidates
   take hours and are not retrained). Each candidate's search is seeded independently, so
   restricting the candidate list does not change the selected model.
   The SELECTED model is compared strictly: metadata (hyperparameters, CV and validation
   metrics, calibration, threshold, its own bootstrap CI, training-data hashes) within 1e-12,
   logistic regression coefficients and the predicted probability of every VALIDATION row
   within 1e-9. Retrained NON-selected candidates' bootstrap CIs are compared within
   CANDIDATE_CI_TOL (1e-6) and their largest difference is reported. Candidates that were not
   retrained are listed under ``candidates_not_retrained``, never counted as differences.
3. Confirm the Phase 07 test-evaluation lock is untouched: reports/evaluation/TEST_RUN.json has
   exactly one completed run and no uncommitted change, every model file still has the hash the
   lock recorded, and the rebuilt test splits have the recorded hashes. Test splits are hashed as
   bytes, never read.

A required external file missing locally (the small public Pima CSV) is downloaded into the
scratch copy only. Writes reports/reproducibility/verify_result.json (with timings). Exit 0 only
if all pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

DATASET_MODULES = ("early_detection", "complications", "readmission")
SKIP_DIRS = {"processed", "interim"}
# raw data files: read by the pipeline, never written, so they may be hard-linked
LINKABLE_SUFFIXES = {".xpt", ".dat", ".csv", ".zip"}
RETRAIN: dict[str, dict[str, Any]] = {
    "A": {
        "dir": "module_a/elevated_risk",
        "config": "module_a_training.yaml",
        "selected": "logistic_regression",
        "restrict": ("models", "logistic_regression"),
        "cmd": ["scripts/train_module_a.py", "--labels", "elevated_risk", "--no-png"],
    },
    "B": {
        "dir": "module_b/cardiovascular",
        "selected": "logistic_regression",
        "config": "module_b.yaml",
        "restrict": None,  # all candidates: their CIs are checked too
        "cmd": [
            "scripts/train_module_b.py",
            "--complications",
            "cardiovascular",
            "--no-survival",
            "--no-png",
        ],
    },
    "C": {
        "dir": "module_c/readmit_30d",
        "config": "module_c_training.yaml",
        "selected": "random_forest",
        "restrict": ("candidates", "random_forest"),
        "cmd": ["scripts/train_module_c.py", "--no-png"],
    },
}
COMPARED_KEYS = (
    "model_type",
    "estimator",
    "features",
    "hyperparameters",
    "fixed_parameters",
    "cv_metrics_train",
    "validation_metrics",
    "calibration",
    "threshold",
    "operating_points",
    "bootstrap_ci",
    "training_data",
)
PROB_TOL = 1e-9
META_TOL = 1e-12
CANDIDATE_CI_TOL = 1e-6  # non-selected candidates' bootstrap CIs (reporting only in training)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def diff(a: Any, b: Any, path: str = "", tol: float = 0.0) -> list[str]:
    """Differences between two JSON values (floats equal within ``tol``)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}/{k}: only in {'committed' if k in a else 'rebuilt'}")
            else:
                out += diff(a[k], b[k], f"{path}/{k}", tol)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in diff(x, y, f"{path}[{i}]", tol)
        ]
    if isinstance(a, float) and isinstance(b, float | int) and not isinstance(b, bool):
        return [] if abs(a - float(b)) <= tol else [f"{path}: {a!r} != {b!r}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def max_abs_difference(a: Any, b: Any) -> float:
    """Largest absolute difference between the numbers of two same-shaped JSON values."""
    if isinstance(a, dict) and isinstance(b, dict):
        return max((max_abs_difference(a[k], b[k]) for k in set(a) & set(b)), default=0.0)
    if isinstance(a, list) and isinstance(b, list):
        return max((max_abs_difference(x, y) for x, y in zip(a, b, strict=False)), default=0.0)
    num = (int, float)
    if isinstance(a, num) and isinstance(b, num) and not isinstance(a, bool | str):
        return abs(float(a) - float(b))
    return 0.0


def _candidate(key: str) -> str | None:
    """``candidate_<name>_uncalibrated`` -> ``<name>``; None for other bootstrap_ci keys."""
    if key.startswith("candidate_") and key.endswith("_uncalibrated"):
        return key.removeprefix("candidate_").removesuffix("_uncalibrated")
    return None


def compare_metadata(
    old: dict[str, Any], new: dict[str, Any], selected: str, retrained: set[str] | None
) -> tuple[list[str], dict[str, Any]]:
    """Strict differences, plus the non-selected candidate CI check (see the module doc).

    ``retrained`` is the set of candidates trained in the scratch run (None: all of them).
    """
    out: list[str] = []
    cand: dict[str, Any] = {
        "compared": [],
        "max_abs_difference": 0.0,
        "tolerance": CANDIDATE_CI_TOL,
        "differences": [],
        "candidates_not_retrained": [],
    }
    for key in COMPARED_KEYS:
        if key not in old and key not in new:
            continue
        a, b = old.get(key), new.get(key)
        if key == "bootstrap_ci" and isinstance(a, dict) and isinstance(b, dict):
            a, b = dict(a), dict(b)
            for k in sorted(set(a) | set(b)):
                name = _candidate(k)
                if name is None or name == selected:
                    continue  # the selected model's own CIs stay in the strict comparison
                ca, cb = a.pop(k, None), b.pop(k, None)
                if retrained is not None and name not in retrained:
                    cand["candidates_not_retrained"].append(name)
                    continue
                cand["compared"].append(name)
                cand["differences"] += diff(ca, cb, f"{key}/{k}", tol=CANDIDATE_CI_TOL)
                cand["max_abs_difference"] = max(
                    cand["max_abs_difference"], max_abs_difference(ca, cb)
                )
        out += diff(a, b, key, tol=META_TOL)
    return out, cand


def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def make_workspace(work: Path) -> None:
    """configs/ and the raw / external dataset files; nothing processed, no models.

    Only data files that the pipeline reads and never writes are hard-linked (saves space for the
    large raw files). Everything else (MANIFEST.json and other text files) is copied: a hard link
    would let a write in the scratch copy, e.g. the Pima download updating MANIFEST.json,
    change this checkout.
    """
    shutil.copytree(ROOT / "configs", work / "configs")
    for module in DATASET_MODULES:
        base = ROOT / "datasets" / module
        for p in base.rglob("*"):
            rel = p.relative_to(base)
            if not p.is_file() or set(rel.parts) & SKIP_DIRS or p.name == "SPLITS.json":
                continue
            dst = work / "datasets" / module / rel
            if p.suffix.lower() in LINKABLE_SUFFIXES:
                _link_or_copy(p, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)


def fetch_missing_external(work: Path, logs: Path) -> list[str]:
    """The Pima CSV is a small public file that may be absent locally: download it into the
    scratch copy (never into this checkout) with the project's own checksum-verifying script."""
    cfg = yaml.safe_load((ROOT / "configs" / "module_a.yaml").read_text(encoding="utf-8"))
    pima = work / cfg["data"]["pima"]
    if pima.exists():
        return []
    run(["scripts/download_pima.py"], work, logs / "download_pima.log")
    return ["pima"]


def run(cmd: list[str], work: Path, log: Path) -> float:
    env = {**os.environ, "GLUCOGUARD_ROOT": str(work), "PYTHONHASHSEED": "0"}
    start = time.monotonic()
    with log.open("w", encoding="utf-8") as fh:
        r = subprocess.run(
            [sys.executable, *cmd], cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT
        )
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed (exit {r.returncode}); see {log}")
    return round(time.monotonic() - start, 1)


def stage_build(work: Path, logs: Path) -> dict[str, Any]:
    seconds = run(["scripts/build_datasets.py"], work, logs / "build_datasets.log")
    results = {}
    for module in DATASET_MODULES:
        committed = json.loads((ROOT / "datasets" / module / "SPLITS.json").read_text("utf-8"))
        rebuilt = json.loads((work / "datasets" / module / "SPLITS.json").read_text("utf-8"))
        d = diff(committed, rebuilt)
        results[module] = {"identical": not d, "differences": d[:20]}
    return {
        "seconds": seconds,
        "manifests": results,
        "ok": all(r["identical"] for r in results.values()),
    }


def _restrict(config: Path, dotted: str, model: str) -> None:
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    *parents, last = dotted.split(".")
    node = cfg
    for k in parents:
        node = node[k]
    if isinstance(node[last], dict):
        node[last] = {model: node[last][model]}
    else:
        assert model in node[last], (dotted, model)
        node[last] = [model]
    config.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")


def _coefficients(model: Any) -> list[float] | None:
    """LR coefficients of a (calibrated) pipeline; None for other estimators."""
    import numpy as np

    seen: list[Any] = [model]
    while seen:
        m = seen.pop()
        if hasattr(m, "coef_"):
            return [float(x) for x in np.ravel(m.coef_)] + [
                float(x) for x in np.ravel(m.intercept_)
            ]
        for attr in ("calibrated_classifiers_", "steps", "estimator", "base_estimator", "model"):
            sub = getattr(m, attr, None)
            if sub is None:
                continue
            if attr == "steps":
                seen += [s for _, s in sub]
            elif isinstance(sub, list):
                seen += sub
            else:
                seen.append(sub)
    return None


def _val_probs(model_dir: Path, meta: dict[str, Any], data_root: Path) -> Any:
    import joblib
    import pandas as pd

    feats = meta["features"]["numeric"] + meta["features"]["categorical"]
    val = pd.read_parquet(data_root / meta["training_data"]["val"]["file"])
    return joblib.load(model_dir / "model.joblib").predict_proba(val[feats])[:, 1]


def stage_train(work: Path, logs: Path, modules: list[str]) -> dict[str, Any]:
    import numpy as np

    results: dict[str, Any] = {}
    for code in modules:
        spec = RETRAIN[code]
        if spec["restrict"] is not None:
            _restrict(work / "configs" / spec["config"], *spec["restrict"])
        seconds = run(spec["cmd"], work, logs / f"train_{code}.log")
        committed_dir, new_dir = ROOT / "models" / spec["dir"], work / "models" / spec["dir"]
        old = json.loads((committed_dir / "metadata.json").read_text("utf-8"))
        new = json.loads((new_dir / "metadata.json").read_text("utf-8"))
        retrained = None if spec["restrict"] is None else {spec["selected"]}
        d, cand = compare_metadata(old, new, spec["selected"], retrained)
        import joblib

        c_old = _coefficients(joblib.load(committed_dir / "model.joblib"))
        c_new = _coefficients(joblib.load(new_dir / "model.joblib"))
        coef_diff = None
        if c_old is not None and c_new is not None:
            coef_diff = float(np.max(np.abs(np.array(c_old) - np.array(c_new))))
        p_old = _val_probs(committed_dir, old, ROOT)
        p_new = _val_probs(new_dir, new, work)
        prob_diff = float(np.max(np.abs(p_old - p_new)))
        results[code] = {
            "model": spec["dir"],
            "seconds": seconds,
            "selected": spec["selected"],
            "metadata_identical": not d,
            "metadata_differences": d[:20],
            "candidate_ci": cand,
            "max_abs_coefficient_difference": coef_diff,
            "max_abs_validation_probability_difference": prob_diff,
            "validation_rows": int(len(p_new)),
            "model_sha256_identical": old.get("model_sha256") == new.get("model_sha256"),
            "ok": not d
            and not cand["differences"]
            and prob_diff <= PROB_TOL
            and (coef_diff is None or coef_diff <= PROB_TOL),
        }
    return {"models": results, "ok": all(r["ok"] for r in results.values())}


def stage_lock(work: Path | None) -> dict[str, Any]:
    lock_path = ROOT / "reports" / "evaluation" / "TEST_RUN.json"
    lock = json.loads(lock_path.read_text("utf-8"))
    runs = lock["runs"]
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", str(lock_path.relative_to(ROOT))],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout.strip()
    r = runs[-1]
    models = {p: sha256(ROOT / p) == h for p, h in r["models"].items() if (ROOT / p).exists()}
    missing_models = [p for p in r["models"] if not (ROOT / p).exists()]
    splits: dict[str, bool] = {}
    if work is not None:
        recorded = {**r["test_splits"], **(r.get("external_files") or {})}
        splits = {p: (work / p).exists() and sha256(work / p) == h for p, h in recorded.items()}
    out = {
        "runs": len(runs),
        "status": r["status"],
        "uncommitted_change": bool(dirty),
        "model_hashes_match": all(models.values()) and not missing_models,
        "models_checked": len(models),
        "models_missing": missing_models,
        "rebuilt_test_split_hashes_match": all(splits.values()) if splits else None,
        "test_splits_checked": len(splits),
        "test_split_mismatches": [p for p, ok in splits.items() if not ok],
    }
    out["ok"] = (
        len(runs) == 1
        and r["status"] == "completed"
        and not dirty
        and out["model_hashes_match"]
        and out["rebuilt_test_split_hashes_match"] is not False
    )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--skip-build", action="store_true", help="stage 1 off (implies no stage 2)")
    ap.add_argument("--skip-train", action="store_true", help="stage 2 off")
    ap.add_argument("--modules", default="A,B,C", help="modules to retrain in stage 2")
    ap.add_argument("--workdir", default=None, help="scratch dir (default: a temp dir)")
    ap.add_argument("--keep", action="store_true", help="keep the scratch dir")
    args = ap.parse_args(argv)

    work = Path(args.workdir or tempfile.mkdtemp(prefix="glucoguard_repro_")).resolve()
    if work == ROOT or ROOT in work.parents:
        ap.error("--workdir must be outside the repository")
    logs = work / "logs"
    report: dict[str, Any] = {
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
    }
    total = time.monotonic()
    try:
        if not args.skip_build:
            if work.exists() and any(work.iterdir()):
                shutil.rmtree(work)
            work.mkdir(parents=True, exist_ok=True)
            logs.mkdir()
            t = time.monotonic()
            make_workspace(work)
            report["downloaded_into_workspace"] = fetch_missing_external(work, logs)
            report["workspace_seconds"] = round(time.monotonic() - t, 1)
            print("stage 1: rebuilding datasets from raw ...", flush=True)
            report["build"] = stage_build(work, logs)
            print(f"  manifests identical: {report['build']['ok']}", flush=True)
            if not args.skip_train:
                mods = [m.strip().upper() for m in args.modules.split(",") if m.strip()]
                print(f"stage 2: retraining {mods} ...", flush=True)
                report["train"] = stage_train(work, logs, mods)
                print(f"  retrained models identical: {report['train']['ok']}", flush=True)
        print("stage 3: test-evaluation lock ...", flush=True)
        report["lock"] = stage_lock(None if args.skip_build else work)
        print(f"  lock untouched: {report['lock']['ok']}", flush=True)
    finally:
        report["total_seconds"] = round(time.monotonic() - total, 1)
        if not args.keep and args.workdir is None:
            shutil.rmtree(work, ignore_errors=True)
    report["ok"] = all(report[k]["ok"] for k in ("build", "train", "lock") if k in report)
    out = ROOT / "reports" / "reproducibility" / "verify_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{'PASS' if report['ok'] else 'FAIL'}: wrote {out.relative_to(ROOT)}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
