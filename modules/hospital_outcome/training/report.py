"""Module C validation report (markdown + JSON + figures + CV results).

Every number comes from the training result; nothing is typed by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import plotly.graph_objects as go

from modules.early_detection.training.figures import LAYOUT, PALETTE, _save, write_figures
from modules.early_detection.training.train import to_jsonable
from modules.hospital_outcome.training.tiers import tier_report_section
from modules.hospital_outcome.training.train import DISCLAIMER, ReadmissionResult
from shared.data_processing.outputs import md_table


def _f(x: float | None, nd: int = 3) -> str:
    if x is None or x != x:
        return "–"
    return f"{x:.{nd}f}"


def _ms(d: dict[str, float], nd: int = 4) -> str:
    return f"{d['mean']:.{nd}f} ± {d['std']:.{nd}f}"


def _ci(d: dict[str, Any], nd: int = 3) -> str:
    return f"{d['estimate']:.{nd}f} ({d['low']:.{nd}f}–{d['high']:.{nd}f})"


def _cm(cm: dict[str, int]) -> str:
    return f"TP {cm['tp']:,} · FP {cm['fp']:,} · FN {cm['fn']:,} · TN {cm['tn']:,}"


def _candidates(r: ReadmissionResult) -> list[str]:
    rows = []
    for name, c in r.candidates.items():
        clf = c.tuning.estimator.named_steps["clf"]
        it = getattr(clf, "best_iteration_", None)
        cv = c.tuning.cv["roc_auc"]
        rows.append(
            [
                f"**{name}**" if name == r.selected else name,
                f"{_ms(cv)} (SE {cv['se']:.4f})",
                _ms(c.tuning.cv["pr_auc"]),
                _f(c.apparent["roc_auc"]),
                _f(c.apparent["roc_auc"] - cv["mean"]),
                _ci(c.val_ci["roc_auc"]),
                _ci(c.val_ci["pr_auc"]),
                _f(c.val["brier"], 4),
                _f(c.max_calibration_error),
                "–" if it is None else str(it),
                f"{c.tuning.search_seconds / 60:.1f}",
            ]
        )
    return md_table(
        [
            "Candidate",
            "CV ROC-AUC (mean ± SD)",
            "CV PR-AUC",
            "In-sample ROC-AUC",
            "In-sample − CV",
            "Val ROC-AUC (95% CI)",
            "Val PR-AUC (95% CI)",
            "Val Brier",
            "Max calib. error",
            "Trees",
            "Tuning (min)",
        ],
        rows,
    ).splitlines()


def _calibration(r: ReadmissionResult) -> list[str]:
    c = r.calibration
    lines = [
        f"- Rule: {c['rule']}.",
        f"- Validation Brier {_f(c['val_brier_before'], 4)} (uncalibrated, class-weighted) → "
        f"{_f(c['val_brier_after'], 4)} (calibrated); ROC-AUC {_f(c['val_roc_auc_before'], 4)} → "
        f"{_f(c['val_roc_auc_after'], 4)}.",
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


def _operating_points(r: ReadmissionResult) -> list[str]:
    names = {"primary": "Primary (sensitivity ≥ 0.80)", "capacity": "Capacity (top 20% risk)"}
    ops = r.operating_points
    keys = list(ops)
    metric_rows = [
        ("Threshold (calibrated probability)", lambda o: _f(o["threshold"], 4)),
        ("Flagged share", lambda o: _f(o["metrics"]["positive_rate"])),
        ("Sensitivity", lambda o: _f(o["metrics"]["recall"])),
        ("Specificity", lambda o: _f(o["metrics"]["specificity"])),
        ("PPV", lambda o: _f(o["metrics"]["precision"])),
        ("NPV", lambda o: _f(o["metrics"]["npv"])),
        ("F1", lambda o: _f(o["metrics"]["f1"])),
        ("Accuracy", lambda o: _f(o["metrics"]["accuracy"])),
        ("Lift (PPV / prevalence)", lambda o: _f(o["metrics"]["lift"], 2)),
        ("Confusion matrix", lambda o: _cm(o["metrics"]["confusion_matrix"])),
    ]
    rows = [[label] + [fn(ops[k]) for k in keys] for label, fn in metric_rows]
    return md_table(["Validation", *[names.get(k, k) for k in keys]], rows).splitlines()


def _subgroups(r: ReadmissionResult) -> list[str]:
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
        f"Overall validation ROC-AUC {_f(r.final['val']['roc_auc'])}. Flag rule (pre-registered): "
        f"ROC-AUC more than {cfg['flag_auc_gap']} below overall **and** >= "
        f"{cfg['min_positives_to_flag']} positives in the subgroup.",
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


def _sensitivity(r: ReadmissionResult) -> list[str]:
    out: list[str] = []
    for key, s in r.sensitivity.items():
        d = s["val_diff"]
        out += [
            f"### Sensitivity analysis: `{key}`",
            "",
            f"{s['description']}. {s['model']} re-tuned on TRAIN ({s['train_rows']:,} encounters, "
            f"{s['train_positives']:,} positive). Differences are full − variant on validation "
            f"(uncalibrated), paired patient bootstrap. {s['note']}",
            "",
        ]
        rows = [
            [
                "CV ROC-AUC (mean ± SD)",
                _ms(s["cv_full"]["roc_auc"]),
                _ms(s["cv_variant"]["roc_auc"]),
                _f(s["cv_full"]["roc_auc"]["mean"] - s["cv_variant"]["roc_auc"]["mean"], 4),
            ],
            [
                "Val ROC-AUC",
                _f(s["val_full"]["roc_auc"]),
                _ci(s["val_variant_ci"]["roc_auc"]),
                _ci(d["roc_auc"], 4),
            ],
            [
                "Val PR-AUC",
                _f(s["val_full"]["pr_auc"]),
                _ci(s["val_variant_ci"]["pr_auc"]),
                _ci(d["pr_auc"], 4),
            ],
        ]
        fe = s.get("val_first_encounters")
        if fe:
            rows.append(
                [
                    f"Val ROC-AUC, first encounters only (n={fe['rows']:,})",
                    _f(fe["full"]["roc_auc"]),
                    _f(fe["variant"]["roc_auc"]),
                    _ci(fe["diff"]["roc_auc"], 4),
                ]
            )
        out += md_table(["Metric", "Full", "Variant", "Difference (95% CI)"], rows).splitlines()
        out.append("")
    return out


def _importance(r: ReadmissionResult) -> list[str]:
    imp = r.importance
    rows = [
        [d["feature"], _f(d["importance"], 4), f"{100 * d['share']:.1f}%"]
        for d in imp["by_feature"][:15]
    ]
    return [
        f"Model-native importance of the selected {r.selected} ({imp['kind']}; expanded columns "
        f"mapped to their source feature by {imp['aggregation']}). A preview only: SHAP "
        "explanations follow in Phase 08. Importance shows what the model uses, not causes.",
        "",
        *md_table(["Feature", "Importance", "Share"], rows).splitlines(),
    ]


def _limitations(r: ReadmissionResult) -> list[str]:
    p = r.operating_points["primary"]["metrics"]
    notes = r.data_notes
    return [
        "- Data are 1999-2008 encounters from 130 US hospitals (UCI Diabetes 130-US): ICD-9 "
        "coding, US care patterns of that period; discharge practice and coding have changed "
        "since. External validity for current or non-US hospitals is unknown.",
        "- Encounter-level data: a patient can have many encounters "
        f"({notes['val_patients_multiple_encounters']:,} of {notes['val_patients']:,} validation "
        "patients have more than one). Splits, CV folds, early stopping and bootstraps are grouped "
        "by patient; readmissions to other hospitals are not captured.",
        '- `payer_code` and `medical_specialty` are mostly "Missing"; missingness itself may '
        "carry information about the hospital (see the sensitivity analysis).",
        "- Class weights shift raw probabilities; the reported probabilities are calibrated on "
        "out-of-fold TRAIN predictions.",
        f"- The primary operating point (sensitivity ≥ 0.80) flags {100 * p['positive_rate']:.0f}% "
        f"of encounters at PPV {p['precision']:.3f}: with modest discrimination, high sensitivity "
        "costs many false positives. The capacity point (top 20%) is how such scores are usually "
        "used.",
        "- Validation only; the held-out test split is evaluated once, in Phase 07.",
    ]


RANK_START = "<!-- validation-ranking:start -->"
RANK_END = "<!-- validation-ranking:end -->"


def ranking_note(meta: dict[str, Any]) -> str:
    """Validation ROC-AUC ranking of the candidates vs the pre-registered (CV) selection."""
    ci = {
        k.removeprefix("candidate_").removesuffix("_uncalibrated"): v["roc_auc"]
        for k, v in meta["bootstrap_ci"].items()
        if k.startswith("candidate_")
    }
    ranked = sorted(ci, key=lambda n: -ci[n]["estimate"])
    sel, best = meta["model_type"], ranked[0]

    def fmt(n: str) -> str:
        c = ci[n]
        return f"{c['estimate']:.4f} (95% CI {c['low']:.4f}–{c['high']:.4f})"

    order = ", ".join(f"{n} {ci[n]['estimate']:.4f}" for n in ranked)
    if best == sel:
        head = f"The selected {sel} also had the highest validation ROC-AUC, {fmt(sel)}."
    else:
        head = (
            f"{best} had the highest validation ROC-AUC, {fmt(best)}, versus {fmt(sel)} for the "
            f"selected {sel}; the confidence intervals overlap. The pre-registered rule selects "
            "on TRAIN cross-validation, not on validation, so the selection stands."
        )
    return "\n".join(
        [
            RANK_START,
            f"**Validation ranking vs pre-registered selection.** {head} Validation ROC-AUC "
            f"(uncalibrated): {order}. All five candidates will be reported on the test split in "
            "Phase 07.",
            RANK_END,
        ]
    )


def _tier_text(r: ReadmissionResult) -> str:
    if "risk_tiers" in r.metadata:
        return tier_report_section(r.metadata["risk_tiers"])
    return (
        f"Risk category: \"{r.metadata['threshold']['categories']['positive']}\" at or above the "
        "primary threshold; `in_top_20_percent` at or above the capacity threshold."
    )


def build_report(r: ReadmissionResult, cfg: dict[str, Any]) -> str:
    out = cfg["output"]
    figures_rel = Path(out["figures_dir"]).relative_to(Path(out["report"]).parent).as_posix()
    rt = r.run_time
    lines = [
        "# Module C – Hospital Outcome: 30-day readmission validation report",
        "",
        f"> {DISCLAIMER}",
        "",
        "Generated by `scripts/train_module_c.py` from `configs/module_c_training.yaml` (rules "
        "pre-registered before training). TRAIN and VALIDATION only; the patient-grouped test "
        "split was not loaded.",
        "",
        f'- Label `{r.label}` = readmitted within 30 days (`readmitted == "<30"`).',
        f"- TRAIN {r.n['train']:,} encounters / {r.n['train_patients']:,} patients "
        f"({r.n['train_pos']:,} positive, prevalence {_f(r.prevalence['train'])}); VALIDATION "
        f"{r.n['val']:,} encounters / {r.n['val_patients']:,} patients ({r.n['val_pos']:,} "
        f"positive, prevalence {_f(r.prevalence['val'])}).",
        "- Rules: ROC-AUC primary; candidates within 1 SE (SD / sqrt(5)) of the best CV mean are "
        "tied and the simplest wins (LR < RF < LightGBM < XGBoost < CatBoost); "
        "StratifiedGroupKFold (5 folds, patient groups) on TRAIN; boosted models stop early on an "
        "inner patient-grouped split (AUC); class weights, no resampling; calibration by "
        "patient-grouped CV Brier, sigmoid if within 0.001; operating points chosen on validation; "
        "95% CIs from 1,000 patient-level bootstrap resamples.",
        "",
        "## Candidates",
        "",
        *_candidates(r),
        "",
        f"**Selected: {r.selected}.** {r.selection_reason}.",
        "",
        ranking_note(r.metadata),
        "",
        f"Uncalibrated candidate calibration curves: [figure]({figures_rel}/{r.stem}"
        "_candidates_calibration.html). Max calib. error = largest |observed − mean predicted| in "
        "a validation bin with n ≥ 50 (uncalibrated, class-weighted probabilities).",
        "",
        "## Calibration of the selected model",
        "",
        *_calibration(r),
        "",
        "## Operating points (validation, calibrated)",
        "",
        *_operating_points(r),
        "",
        _tier_text(r),
        "",
        "## Subgroups",
        "",
        *_subgroups(r),
        "",
        *_sensitivity(r),
        "## Feature importance (preview)",
        "",
        *_importance(r),
        "",
        "## Concerns",
        "",
        *([f"- {c}" for c in r.concerns] or ["- none raised by the automatic checks"]),
        "",
        f"Run time: total {rt['total'] / 60:.1f} min (tuning "
        + ", ".join(f"{n} {rt[n] / 60:.1f}" for n in r.candidates)
        + f"; calibration {rt['calibration'] / 60:.1f}; sensitivity analyses "
        f"{rt['sensitivity_analyses'] / 60:.1f}) on {r.metadata['libraries'].get('python')} "
        "Python.",
        "",
        "## Limitations",
        "",
        *_limitations(r),
        "",
        f"Figures: [ROC]({figures_rel}/{r.stem}_roc.html) · [PR]({figures_rel}/{r.stem}_pr.html) · "
        f"[calibration]({figures_rel}/{r.stem}_calibration.html) · "
        f"[subgroups]({figures_rel}/{r.stem}_subgroups.html)",
    ]
    return "\n".join(lines).rstrip() + "\n"


def candidates_calibration_figure(r: ReadmissionResult) -> go.Figure:
    fig = go.Figure()
    for i, (name, c) in enumerate(r.candidates.items()):
        rows = c.calibration_curve
        fig.add_trace(
            go.Scatter(
                x=[b["mean_predicted"] for b in rows],
                y=[b["observed"] for b in rows],
                mode="lines+markers",
                name=name,
                text=[f"n={b['n']}" for b in rows],
                hovertemplate="predicted %{x:.3f}<br>observed %{y:.3f}<br>%{text}",
                line=dict(color=PALETTE[i % len(PALETTE)], width=2),
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[0, 1], y=[0, 1], mode="lines", name="perfect", line=dict(color="#999", dash="dot")
        )
    )
    fig.update_layout(
        title=f"Uncalibrated candidates on validation - {r.label} (class-weighted training)",
        xaxis_title="Mean predicted probability",
        yaxis_title="Observed proportion",
        **dict(LAYOUT, legend=dict(yanchor="top", y=0.98, xanchor="left", x=0.02)),
    )
    return fig


def metrics_payload(r: ReadmissionResult) -> dict[str, Any]:
    return to_jsonable(
        {
            r.label: {
                "n": r.n,
                "prevalence": r.prevalence,
                "candidates": {
                    n: {
                        "best_params": c.tuning.best_params,
                        "cv": c.tuning.cv,
                        "cv_folds": c.tuning.cv_folds,
                        "in_sample": c.apparent,
                        "val": c.val,
                        "val_ci": c.val_ci,
                        "calibration_curve": c.calibration_curve,
                        "max_calibration_error": c.max_calibration_error,
                    }
                    for n, c in r.candidates.items()
                },
                "selected": r.selected,
                "selection_reason": r.selection_reason,
                "calibration": r.calibration,
                "final": r.final,
                "operating_points": r.operating_points,
                "subgroups": r.subgroups,
                "sensitivity_analyses": r.sensitivity,
                "feature_importance": r.importance,
                "concerns": r.concerns,
                "data_notes": r.data_notes,
                "version": r.metadata["version"],
            }
        }
    )


def write_report(r: ReadmissionResult, cfg: dict[str, Any], root: Path, png: bool = True) -> None:
    out = cfg["output"]
    report = root / out["report"]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(build_report(r, cfg), encoding="utf-8")
    (root / out["metrics_json"]).write_text(
        json.dumps(metrics_payload(r), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    fig_dir = root / out["figures_dir"]
    write_figures(r, fig_dir, png=png)  # type: ignore[arg-type]
    _save(candidates_calibration_figure(r), fig_dir, f"{r.stem}_candidates_calibration", png)
    cv_dir = root / out["cv_results_dir"]
    cv_dir.mkdir(parents=True, exist_ok=True)
    for name, c in r.candidates.items():
        c.tuning.cv_results.to_csv(
            cv_dir / f"{r.label}_{name}.csv", index=False, float_format="%.6g"
        )


__all__ = ["build_report", "metrics_payload", "ranking_note", "write_report"]
