"""Module B validation report (markdown + JSON + figures + CV results).

Every number comes from the training results objects; nothing is typed by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from modules.complication_intelligence.cardiovascular.survival.train import SurvivalResult
from modules.complication_intelligence.training.train import (
    DISCLAIMER,
    REPORT_FLAGS,
    ClassifierResult,
)
from modules.early_detection.training.figures import write_figures
from modules.early_detection.training.train import to_jsonable
from shared.data_processing.outputs import md_table


def _f(x: float | None, nd: int = 3) -> str:
    if x is None or x != x:
        return "–"
    return f"{x:.{nd}f}"


def _ms(d: dict[str, float], nd: int = 3) -> str:
    return f"{d['mean']:.{nd}f} ± {d['std']:.{nd}f}"


def _ci(d: dict[str, float], nd: int = 3) -> str:
    return f"{d['estimate']:.{nd}f} ({d['low']:.{nd}f}–{d['high']:.{nd}f})"


def _cm(cm: dict[str, int]) -> str:
    return f"TP {cm['tp']:,} · FP {cm['fp']:,} · FN {cm['fn']:,} · TN {cm['tn']:,}"


def _summary(results: list[ClassifierResult]) -> list[str]:
    rows = []
    for r in results:
        t = r.final["at_threshold"]
        rows.append(
            [
                r.name,
                f"`{r.label}`",
                f"{r.n['train']:,} / {r.n['train_pos']:,}",
                f"{r.n['val']:,} / {r.n['val_pos']:,}",
                r.selected,
                _ci(r.final["val_ci"]["roc_auc"]),
                _ci(r.final["val_ci"]["pr_auc"]),
                _f(r.final["threshold"], 4),
                f"{_f(t['recall'])} / {_f(t['specificity'])}",
                f"{_f(t['precision'])} / {_f(t['npv'])}",
            ]
        )
    return md_table(
        [
            "Complication",
            "Label",
            "Train n / pos",
            "Val n / pos",
            "Selected",
            "Val ROC-AUC (95% CI)",
            "Val PR-AUC (95% CI)",
            "Threshold",
            "Sens / Spec",
            "PPV / NPV",
        ],
        rows,
    ).splitlines()


def _candidates(r: ClassifierResult) -> list[str]:
    rows = []
    for name, c in r.candidates.items():
        clf = c.tuning.estimator.named_steps["clf"]
        it = getattr(clf, "best_iteration_", None)
        rows.append(
            [
                f"**{name}**" if name == r.selected else name,
                _ms(c.tuning.cv["roc_auc"]),
                _ms(c.tuning.cv["pr_auc"]),
                _f(c.apparent["roc_auc"]),
                _f(c.apparent["roc_auc"] - c.tuning.cv["roc_auc"]["mean"]),
                _ci(c.val_ci["roc_auc"]),
                _ci(c.val_ci["pr_auc"]),
                _f(c.val["brier"], 4),
                "–" if it is None else str(it),
            ]
        )
    return md_table(
        [
            "Candidate",
            "CV ROC-AUC (mean ± SD)",
            "CV PR-AUC (mean ± SD)",
            "In-sample ROC-AUC",
            "In-sample − CV",
            "Val ROC-AUC (95% CI)",
            "Val PR-AUC (95% CI)",
            "Val Brier",
            "Trees (refit)",
        ],
        rows,
    ).splitlines()


def _calibration(r: ClassifierResult) -> list[str]:
    c = r.calibration
    lines = [
        f"- Rule: {c['rule']}.",
        f"- Validation Brier {_f(c['val_brier_before'], 4)} (uncalibrated) → "
        f"{_f(c['val_brier_after'], 4)} (calibrated); ROC-AUC {_f(c['val_roc_auc_before'])} → "
        f"{_f(c['val_roc_auc_after'])}.",
        f"- Mean predicted {_f(c['mean_predicted_val'])} vs observed {_f(c['observed_val'])}; "
        f"max |observed − predicted| in bins with n ≥ 50: {_f(c['max_error_after'])}.",
        "",
    ]
    rows = [
        [
            f"{b['bin_low']:.1f}–{b['bin_high']:.1f}",
            f"{b['n']:,}",
            _f(b["mean_predicted"]),
            _f(b["observed"]),
        ]
        for b in c["curve_after"]
    ]
    return lines + md_table(["Bin", "n", "Mean predicted", "Observed"], rows).splitlines()


def _threshold(r: ClassifierResult) -> list[str]:
    t = r.final["at_threshold"]
    v = r.final["val"]
    rows = [
        ["Threshold (calibrated probability)", _f(r.final["threshold"], 4)],
        ["Accuracy", _f(t["accuracy"])],
        ["Precision (PPV)", _f(t["precision"])],
        ["Recall (sensitivity)", _f(t["recall"])],
        ["Specificity", _f(t["specificity"])],
        ["NPV", _f(t["npv"])],
        ["F1", _f(t["f1"])],
        ["Flagged share", _f(t["positive_rate"])],
        ["Brier", _f(v["brier"], 4)],
        ["Confusion matrix", _cm(t["confusion_matrix"])],
    ]
    return md_table(["Validation metric", "Value"], rows).splitlines()


def _subgroups(r: ClassifierResult) -> list[str]:
    cfg = r.metadata["subgroup_check"]
    rows = []
    for g in r.subgroups:
        flag = (
            "**flagged**"
            if g["flagged"]
            else ("below gap, < min positives (not flagged)" if g["below_gap"] else "")
        )
        rows.append(
            [
                g["variable"],
                g["group"],
                f"{g['n']:,}",
                f"{g['positives']:,}",
                _f(g["roc_auc"]),
                _f(g["prevalence"]),
                _f(g["mean_predicted"]),
                flag,
            ]
        )
    head = [
        f"Overall validation ROC-AUC {_f(r.final['val']['roc_auc'])}. Flag rule "
        f"(pre-registered): ROC-AUC more than {cfg['flag_auc_gap']} below overall **and** "
        f">= {cfg['min_positives_to_flag']} positives in the subgroup. Race column: "
        f"`{cfg['race_column']}`.",
        "",
    ]
    return (
        head
        + md_table(
            [
                "Variable",
                "Group",
                "n",
                "Positives",
                "ROC-AUC",
                "Observed",
                "Mean predicted",
                "Flag",
            ],
            rows,
        ).splitlines()
    )


def _sensitivity(r: ClassifierResult) -> list[str]:
    out: list[str] = []
    for key, s in r.sensitivity.items():
        d = s["val_diff"]
        out += [
            f"#### Sensitivity analysis: `{key}`",
            "",
            f"Selected model type ({s['model']}) re-tuned on TRAIN without "
            f"{', '.join(f'`{c}`' for c in s['dropped'])}. Differences are full − reduced, "
            "paired bootstrap on validation (uncalibrated probabilities). "
            f"{s['note']}",
            "",
        ]
        rows = [
            [
                "CV ROC-AUC (mean ± SD)",
                _ms(s["cv_full"]["roc_auc"]),
                _ms(s["cv_reduced"]["roc_auc"]),
                _f(s["cv_diff_mean"], 4),
            ],
            [
                "Val ROC-AUC",
                _f(s["val_full"]["roc_auc"]),
                _ci(s["val_reduced_ci"]["roc_auc"]),
                _ci(d["roc_auc"], 4),
            ],
            [
                "Val PR-AUC",
                _f(s["val_full"]["pr_auc"]),
                _ci(s["val_reduced_ci"]["pr_auc"]),
                _ci(d["pr_auc"], 4),
            ],
        ]
        out += md_table(["Metric", "Full", "Reduced", "Difference (95% CI)"], rows).splitlines()
        out.append("")
    return out


def _classifier_section(r: ClassifierResult, figures_rel: str) -> list[str]:
    b = r.feature_budget
    lines = [
        f"## {r.name} – `{r.label}`",
        "",
        f"- TRAIN {r.n['train']:,} rows ({r.n['train_pos']:,} positive, prevalence "
        f"{_f(r.prevalence['train'])}); VALIDATION {r.n['val']:,} rows ({r.n['val_pos']:,} "
        f"positive, prevalence {_f(r.prevalence['val'])}).",
        f"- Features ({b['n_features']}, budget {b['budget']} = {b['train_positives']} train "
        f"positives / {b['events_per_variable']}, counted {b['counted']}): "
        + ", ".join(
            f"`{c}`"
            for c in r.metadata["features"]["numeric"] + r.metadata["features"]["categorical"]
        )
        + ".",
        "",
    ]
    if r.n["val_pos"] < int(r.metadata["preregistered_rules"]["wide_ci_warning_below_positives"]):
        lines += [
            f"> **Wide confidence intervals:** only {r.n['val_pos']} validation positives. "
            "Treat validation point estimates as rough.",
            "",
        ]
    lines += ["### Candidates (TRAIN CV, in-sample and VALIDATION)", ""] + _candidates(r)
    lines += ["", f"**Selected: {r.selected}.** {r.selection_reason}.", ""]
    lines += ["### Calibration", ""] + _calibration(r) + [""]
    lines += ["### At the threshold", ""] + _threshold(r) + [""]
    lines += ["### Subgroups", ""] + _subgroups(r) + [""]
    lines += _sensitivity(r)
    lines += ["### Concerns", ""]
    lines += [f"- {c}" for c in r.concerns] or ["- none raised by the automatic checks"]
    stem = r.label
    lines += [
        "",
        f"Figures: [ROC]({figures_rel}/{stem}_roc.html) · [PR]({figures_rel}/{stem}_pr.html) · "
        f"[calibration]({figures_rel}/{stem}_calibration.html) · "
        f"[subgroups]({figures_rel}/{stem}_subgroups.html)",
        "",
    ]
    return lines


def _survival_section(s: SurvivalResult) -> list[str]:
    m = s.metadata
    lines = [
        "## Exploratory: cardiovascular mortality (Cox PH)",
        "",
        f"> **{m.get('status_note') or 'Exploratory only.'}**",
        "",
        f"- Events (cardiovascular deaths): TRAIN {s.events['train']} of {s.n['train']:,}; "
        f"VALIDATION {s.events['val']} of {s.n['val']:,}. Other deaths are censored.",
        f"- Ridge penalizer {s.penalizer} chosen by {m['preregistered_rules']['cv_folds']}-fold "
        "CV C-index on TRAIN: "
        + ", ".join(f"{k}: {_ms(v)}" for k, v in s.penalizer_cv.items())
        + ".",
        f"- C-index: TRAIN (in-sample) {_f(s.c_index_train)}; VALIDATION {_ci(s.c_index_val)} "
        f"({s.c_index_val['n']} bootstrap resamples).",
        "",
    ]
    ph = {r["predictor"]: r for r in s.ph}
    rows = [
        [
            c["predictor"],
            _f(c["coef"]),
            _f(c["hazard_ratio_per_sd"]),
            _f(c["p"], 4),
            _f(ph[c["predictor"]]["p"], 4) if c["predictor"] in ph else "–",
            "**violation**" if ph.get(c["predictor"], {}).get("violation") else "",
        ]
        for c in s.coefficients
    ]
    lines += md_table(
        ["Predictor (standardised)", "Coef", "HR per SD", "p", "Schoenfeld p", "PH"], rows
    ).splitlines()
    cal = s.calibration
    lines += [
        "",
        f"5-year ({cal['horizon_months']:.0f} months) calibration on VALIDATION by "
        "predicted-risk group (Kaplan-Meier observed):",
        "",
    ]
    rows = [
        [
            str(g["group"]),
            f"{g['n']:,}",
            str(g["events_by_horizon"]),
            str(g["events_total"]),
            str(g["followed_to_horizon"]),
            _f(g["mean_predicted"]),
            _f(g["observed_km"]),
        ]
        for g in cal["groups"]
    ]
    lines += md_table(
        [
            "Group",
            "n",
            "Events ≤ 5 y",
            "Events total",
            "Followed ≥ 5 y",
            "Mean predicted",
            "Observed (KM)",
        ],
        rows,
    ).splitlines()
    lines += ["", "Concerns:", ""] + [f"- {c}" for c in s.concerns] + [""]
    return lines


def build_report(
    results: list[ClassifierResult], survival: SurvivalResult | None, cfg: dict[str, Any]
) -> str:
    out = cfg["modelling"]["output"]
    figures_rel = Path(out["figures_dir"]).relative_to(Path(out["report"]).parent).as_posix()
    lines = [
        "# Module B – Complication Intelligence: validation report",
        "",
        f"> {DISCLAIMER}",
        "",
        "Generated by `scripts/train_module_b.py` from `configs/module_b.yaml`. TRAIN and "
        "VALIDATION only (NHANES 2011-2016; neuropathy 1999-2004 stratified split). The "
        "2017-2018 cycle and the neuropathy test split were not loaded; they are evaluated in "
        "Phase 07. Labels are cross-sectional: the models describe associations with an existing "
        "complication, not the future risk of developing one.",
        "",
        "Pre-registered rules (committed before training): primary metric ROC-AUC; candidates "
        "within 1 CV SD of the best are tied and the simplest wins (logistic regression < "
        "LightGBM < XGBoost); calibration by CV Brier on TRAIN, sigmoid when the difference "
        "< 0.001; threshold = highest calibrated probability with validation sensitivity >= "
        "0.80; at most train positives / 10 features. Confidence intervals: 1,000-resample "
        "percentile bootstrap of the validation set. Unweighted (no survey weights).",
        "",
        f"Automatic concern flags (reporting only): in-sample − CV ROC-AUC > "
        f"{REPORT_FLAGS['train_cv_gap']}, |CV − validation| > {REPORT_FLAGS['cv_val_gap']}, "
        f"calibration error > {REPORT_FLAGS['max_calibration_error']}, wide CI when validation "
        "positives < 100, subgroup flags per the pre-registered rule.",
        "",
        "## Summary",
        "",
        *_summary(results),
        "",
    ]
    for r in results:
        lines += _classifier_section(r, figures_rel)
    if survival is not None:
        lines += _survival_section(survival)
    return "\n".join(lines).rstrip() + "\n"


def metrics_payload(
    results: list[ClassifierResult], survival: SurvivalResult | None
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for r in results:
        out[r.name] = {
            "label": r.label,
            "n": r.n,
            "prevalence": r.prevalence,
            "feature_budget": r.feature_budget,
            "candidates": {
                n: {
                    "best_params": c.tuning.best_params,
                    "cv": c.tuning.cv,
                    "cv_folds": c.tuning.cv_folds,
                    "in_sample": c.apparent,
                    "val": c.val,
                    "val_ci": c.val_ci,
                }
                for n, c in r.candidates.items()
            },
            "selected": r.selected,
            "selection_reason": r.selection_reason,
            "calibration": r.calibration,
            "final": r.final,
            "subgroups": r.subgroups,
            "sensitivity_analyses": r.sensitivity,
            "concerns": r.concerns,
            "data_notes": r.data_notes,
            "version": r.metadata["version"],
        }
    if survival is not None:
        out[survival.name] = {
            k: v
            for k, v in survival.metadata.items()
            if k not in {"libraries", "created_at", "model_sha256", "model_file"}
        }
    return to_jsonable(out)


def write_report(
    results: list[ClassifierResult],
    survival: SurvivalResult | None,
    cfg: dict[str, Any],
    root: Path,
    png: bool = True,
) -> None:
    out = cfg["modelling"]["output"]
    report = root / out["report"]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(build_report(results, survival, cfg), encoding="utf-8")
    (root / out["metrics_json"]).write_text(
        json.dumps(metrics_payload(results, survival), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for r in results:
        write_figures(r, root / out["figures_dir"], png=png)  # type: ignore[arg-type]
    cv_dir = root / out["cv_results_dir"]
    cv_dir.mkdir(parents=True, exist_ok=True)
    for r in results:
        for name, c in r.candidates.items():
            c.tuning.cv_results.to_csv(
                cv_dir / f"{r.name}_{name}.csv", index=False, float_format="%.6g"
            )


__all__ = ["build_report", "metrics_payload", "write_report"]
