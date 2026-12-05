"""reports/evaluation/final_evaluation_report.md, generated from the results dict only.

No number in the report is typed by hand: every value is read from the evaluation results
(scripts/evaluate_all.py). The fixed text explains how to read the numbers and what they do and
do not show.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from shared.evaluation.dashboard import iter_models

DISCLAIMER = (
    "> **Research prototype - not a clinical diagnosis tool.** These are results on held-out "
    "research data. They are not diagnostic accuracy, and they do not show that any model "
    "improves care."
)
DCA_POINTS = [0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50]


def f(x: Any, d: int = 3) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    if isinstance(x, int) and not isinstance(x, bool):
        return f"{x:,}"
    return f"{x:.{d}f}"


def ci(c: dict[str, Any] | None, d: int = 3) -> str:
    if not c:
        return "n/a"
    return f"{f(c['estimate'], d)} ({f(c['low'], d)}-{f(c['high'], d)})"


def pct(x: Any, d: int = 1) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{100 * x:.{d}f}%"


def table(header: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out + [""]


def _flags(m: dict[str, Any]) -> str:
    out = []
    if m["val_vs_test"]["roc_auc_drop_flagged"]:
        out.append("ROC-AUC drop > 0.05")
    if m["test"]["calibration_flags"]:
        out.append("calibration")
    if m["flagged_subgroups"]:
        out.append(f"{len(m['flagged_subgroups'])} subgroup(s)")
    return ", ".join(out) or "none"


def summary_section(results: dict[str, Any]) -> list[str]:
    rows = []
    for m in iter_models(results):
        t = m["test"]
        vt = m["val_vs_test"]["metrics"]["roc_auc"]
        rows.append(
            [
                f"`{m['id']}`",
                m.get("role") or "",
                m["selected_model"],
                f"{f(t['n'])} / {f(t['positives'])}",
                ci(t["discrimination"]["roc_auc"]),
                ci(t["discrimination"]["pr_auc"]),
                f(t["brier"], 4),
                f(vt["validation"]),
                f"{f(vt['drop'])} ({f(vt['low'])} to {f(vt['high'])})",
                _flags(m),
            ]
        )
    return [
        "## Summary: every evaluated model on its test set",
        "",
        "ROC-AUC and PR-AUC with 95% bootstrap CIs (1,000 draws; Module C resamples patients). "
        "Drop = validation minus test (positive = worse on test), CI from independent "
        "bootstraps. Flags use the pre-registered rules in configs/evaluation_plan.yaml.",
        "",
        *table(
            ["Model", "Role", "Selected", "Test n / positives", "Test ROC-AUC", "Test PR-AUC",
             "Brier", "Val ROC-AUC", "ROC-AUC drop", "Flags"],
            rows,
        ),  # fmt: skip
    ]


def _primary_table(m: dict[str, Any]) -> list[str]:
    t = m["test"]
    lines = [
        f"Test: n = {f(t['n'])}, positives = {f(t['positives'])} "
        f"(prevalence {pct(t['prevalence'])})"
        + (f", patients = {f(t['groups'])}" if t.get("groups") else "")
        + f". ROC-AUC {ci(t['discrimination']['roc_auc'])}; PR-AUC "
        f"{ci(t['discrimination']['pr_auc'])}; Brier {f(t['brier'], 4)}.",
        "",
    ]
    rows = []
    for name, op in t["operating_points"].items():
        c = op["ci"]
        cm = op["confusion_matrix"]
        rows.append(
            [
                name,
                f(op["threshold"], 4),
                ci(c["sensitivity"]),
                ci(c["specificity"]),
                ci(c["ppv"]),
                ci(c["npv"]),
                f(op["f1"]),
                f(op["accuracy"]),
                pct(op["flagged_share"]),
                f(op["lift"], 2) if "lift" in op else "-",
                f"TP {cm['tp']:,} / FP {cm['fp']:,} / FN {cm['fn']:,} / TN {cm['tn']:,}",
            ]
        )
    return lines + table(
        ["Operating point", "Threshold (from validation)", "Sensitivity", "Specificity", "PPV",
         "NPV", "F1", "Accuracy", "Flagged", "Lift", "Confusion matrix"],
        rows,
    )  # fmt: skip


def _val_test_table(m: dict[str, Any]) -> list[str]:
    vt = m["val_vs_test"]
    rows = [
        [k, f(r["validation"], 4), f(r["test"], 4), f"{f(r['drop'], 4)}",
         f"{f(r['low'], 4)} to {f(r['high'], 4)}"]
        for k, r in vt["metrics"].items()
    ]  # fmt: skip
    note = (
        f"**Flag:** ROC-AUC drop {f(vt['metrics']['roc_auc']['drop'])} > {vt['flag_limit']}."
        if vt["roc_auc_drop_flagged"]
        else f"ROC-AUC drop is not above the {vt['flag_limit']} flag limit."
    )
    return [
        "**Validation vs test** (threshold metrics at the primary threshold; drop = validation "
        "minus test; for Brier a negative drop means test is worse):",
        "",
        *table(["Metric", "Validation", "Test", "Drop", "95% CI of drop"], rows),
        note,
        "",
    ]


def _calibration(m: dict[str, Any]) -> list[str]:
    c = m["test"]["calibration"]
    flags = m["test"]["calibration_flags"]
    rows = [
        [f"{f(r['bin_low'], 1)}-{f(r['bin_high'], 1)}", f(r["n"]), f(r["mean_predicted"]),
         f(r["observed"]), f(r["observed"] - r["mean_predicted"])]
        for r in c["curve"]
    ]  # fmt: skip
    return [
        f"**Calibration (test):** observed {f(c['observed'])} vs mean predicted "
        f"{f(c['expected'])} (in-the-large {f(c['in_the_large'])}, observed/expected "
        f"{f(c['observed_expected_ratio'], 2)}); recalibration intercept {f(c['intercept'], 2)}, "
        f"slope {f(c['slope'], 2)}; largest bin error {f(c['max_bin_error'])} (bins with "
        f"n >= {c['max_bin_error_min_n']}).",
        "",
        "Calibration flags: " + ("; ".join(flags) if flags else "none") + ".",
        "",
        *table(["Predicted bin", "n", "Mean predicted", "Observed", "Observed - predicted"], rows),
    ]


def _decision_curve(m: dict[str, Any]) -> list[str]:
    rows_all = m["test"]["decision_curve"]
    by_t = {round(r["threshold"], 2): r for r in rows_all}
    rows = [
        [f(t, 2), f(by_t[t]["model"], 4), f(by_t[t]["treat_all"], 4), "0"]
        for t in DCA_POINTS
        if t in by_t
    ]
    better = [r["threshold"] for r in rows_all if r["model"] > max(r["treat_all"], 0.0)]
    span = (
        f"The model's net benefit is above both treat-all and treat-none at {len(better)} of "
        f"{len(rows_all)} thresholds between {f(rows_all[0]['threshold'], 2)} and "
        f"{f(rows_all[-1]['threshold'], 2)}"
        + (f" (from {f(min(better), 2)} to {f(max(better), 2)})." if better else ".")
    )
    return [
        "**Decision curve (test):** net benefit = TP/N - FP/N x t/(1-t). " + span,
        "",
        *table(["Threshold", "Model", "Treat all", "Treat none"], rows),
    ]


def _subgroups(m: dict[str, Any]) -> list[str]:
    rows = [
        [r["variable"], r["group"], f(r["n"]), f(r["positives"]), pct(r["prevalence"]),
         f(r["roc_auc"]), f(r["pr_auc"]), f(r["mean_predicted"]), f(r["observed"]),
         f(r["sensitivity"]), f(r["ppv"]),
         "**flagged**" if r["flagged"] else ("< 30 positives" if r["too_few_positives"] else "")]
        for r in m["subgroups"]
    ]  # fmt: skip
    flagged = m["flagged_subgroups"]
    return [
        "**Subgroups (test).** Flagged only if ROC-AUC is more than 0.05 below the overall test "
        "ROC-AUC and the group has >= 30 positives. Flagged: "
        + (", ".join(f"`{g}`" for g in flagged) if flagged else "none")
        + ".",
        "",
        *table(
            ["Variable", "Group", "n", "Positives", "Prevalence", "ROC-AUC", "PR-AUC",
             "Mean predicted", "Observed", "Sensitivity", "PPV", "Note"],
            rows,
        ),  # fmt: skip
    ]


def _errors(m: dict[str, Any], max_cols: int = 6) -> list[str]:
    e = m["errors"]
    cells = e["cells"]
    numeric = list(next(iter(cells.values()))["numeric_mean"])[:max_cols]
    rows = [
        [cell.upper(), f(c["n"]), f(c["mean_predicted"])]
        + [f(c["numeric_mean"][col], 2) for col in numeric]
        for cell, c in cells.items()
    ]
    return [
        f"**False positives / negatives** at the primary threshold ({f(e['threshold'], 4)}): "
        "means by confusion-matrix cell (first numeric inputs; full profile in the dashboard "
        "JSON and test_results.json).",
        "",
        *table(["Cell", "n", "Mean predicted", *numeric], rows),
    ]


def _candidates(m: dict[str, Any]) -> list[str]:
    sec = m.get("secondary")
    if not sec:
        return []
    rows = []
    for name, c in sec["candidates"].items():
        v = c["validation"]
        rows.append(
            [
                ("**" + name + "** (selected)") if c["selected"] else name,
                f(c["cv_mean_primary_train"], 4),
                f(v["recomputed"], 4),
                "yes" if v["reproduced"] else f"**not reproduced** (stored {f(v['stored'], 4)})",
                ci(c["test"]["roc_auc"]),
                ci(c["test"]["pr_auc"]),
                f(c["test"]["brier"], 4),
            ]
        )
    out = [
        "**All candidates on test (secondary, transparency only; uncalibrated, as compared on "
        "validation).** Non-selected candidates were refitted on TRAIN from their stored "
        f"hyperparameters. CV mean = {sec['primary_metric_for_best_alternative']} on TRAIN.",
        "",
        *table(
            ["Candidate", "CV mean (TRAIN)", "Validation ROC-AUC", "Reproduced",
             "Test ROC-AUC", "Test PR-AUC", "Test Brier"],
            rows,
        ),  # fmt: skip
    ]
    p = sec.get("paired_vs_best_alternative")
    if p:
        d = p["difference"]
        out += [
            f"Paired test difference, selected (`{p['selected']}`) minus best alternative by CV "
            f"(`{p['alternative']}`), uncalibrated: ROC-AUC {ci(d['roc_auc'], 4)}, PR-AUC "
            f"{ci(d['pr_auc'], 4)}. Reported only; it does not change the selected model.",
            "",
        ]
    return out


def model_section(
    m: dict[str, Any], figures: dict[str, list[str]], level: str = "###"
) -> list[str]:
    head = [
        f"{level} `{m['id']}` - {m['label']}",
        "",
        f"Selected model: {m['selected_model']} ({m['calibration_method']} calibration), version "
        f"`{m['version']}`."
        + (f" Role: {m['role']}." if m.get("role") else "")
        + (f" {m['note']}" if m.get("note") else ""),
        "",
        f"Validation reproduced from the saved model: ROC-AUC "
        f"{f(m['validation_reproduced']['recomputed'], 6)} (stored "
        f"{f(m['validation_reproduced']['stored'], 6)}).",
        "",
    ]
    figs = figures.get(m["id"], [])
    links = [f"[{n}](figures/{n})" for n in figs if n.endswith(".html")]
    tail = ["Figures: " + ", ".join(links), ""] if links else []
    return (
        head
        + _primary_table(m)
        + _val_test_table(m)
        + _calibration(m)
        + _decision_curve(m)
        + _subgroups(m)
        + _errors(m)
        + _candidates(m)
        + tail
    )


# ----------------------------------------------------------------------- module extras
def _module_a_extras(a: dict[str, Any]) -> list[str]:
    out = ["### Module A extras", ""]
    rows = []
    for label, m in a["models"].items():
        u, w = m["survey_weighted"]["unweighted"], m["survey_weighted"]["weighted"]
        for k in ("roc_auc", "pr_auc", "brier", "prevalence", "sensitivity", "specificity",
                  "ppv", "npv", "flagged_share"):  # fmt: skip
            rows.append([label, k, f(u[k], 4), f(w[k], 4)])
    out += [
        "**Survey-weighted (WTMEC2YR) vs unweighted, test.** Weighted values are population "
        "point estimates; design-based CIs are not computed.",
        "",
        *table(["Model", "Metric", "Unweighted", "Weighted"], rows),
    ]
    rows = []
    for label, m in a["models"].items():
        s = m["fpg_sensitivity"]
        if "roc_auc" in s:
            rows.append([label, s["label"], f(s["n"]), f(s["positives"]), ci(s["roc_auc"]),
                         ci(s["pr_auc"]), f(s["sensitivity"]), f(s["specificity"]),
                         f(s["ppv"])])  # fmt: skip
        else:
            rows.append([label, s["label"], f(s["n"]), "-", s.get("note", ""), "", "", "", ""])
    out += [
        "**FPG sensitivity labels (fasting subsample only; HbA1c-or-FPG definitions).**",
        "",
        *table(["Model", "Label", "n", "Positives", "ROC-AUC", "PR-AUC", "Sensitivity",
                "Specificity", "PPV"], rows),  # fmt: skip
    ]
    h = a["extras"]["hba1c_instrument"]
    out += [
        f"**HbA1c instrument period.** {h['status']}.",
        "",
        *table(
            ["Split", "n", "Mean HbA1c", "Share >= 5.7%", "Share >= 6.5%"],
            [[s, f(h[s]["n"]), f(h[s]["mean"], 2), pct(h[s]["share_ge_5_7"]),
              pct(h[s]["share_ge_6_5"])] for s in ("validation", "test")],
        ),  # fmt: skip
    ]
    out += ["**BP method, TRAIN vs TEST** (SBP / DBP mean ± SD, mmHg):", ""]
    out += table(
        ["Split", "BP method", "n", "Share", "SBP", "DBP"],
        [[r["split"], r["bp_method"], f(r["n"]), pct(r["share"]),
          f"{f(r['sbp_mean']['mean'], 1)} ± {f(r['sbp_mean']['sd'], 1)}",
          f"{f(r['dbp_mean']['mean'], 1)} ± {f(r['dbp_mean']['sd'], 1)}"]
         for r in a["extras"]["bp_method"]],
    )  # fmt: skip
    rows = []
    for label, m in a["models"].items():
        n = m["test_notes"]
        wb = n["worst_calibration_bin"]
        ma = n["mexican_american"][0] if n["mexican_american"] else None
        rows.append(
            [
                label,
                f"{f(ma['roc_auc'])} (n {f(ma['n'])}, pos {f(ma['positives'])}; overall "
                f"{f(m['test']['discrimination']['roc_auc']['estimate'])})" if ma else "n/a",
                (f"{f(abs(wb['observed'] - wb['mean_predicted']))} in "
                 f"{f(wb['bin_low'], 1)}-{f(wb['bin_high'], 1)}") if wb else "n/a",
                pct(n["age_top_coded"]["share"]),
                pct(n["insufficient_data"]["share"]),
            ]
        )  # fmt: skip
    out += [
        "**Validation limitations re-checked on test.**",
        "",
        *table(["Model", "Mexican American ROC-AUC", "Worst calibration bin (n >= 50)",
                "Age top-coded (80)", "Would be insufficient_data"], rows),  # fmt: skip
    ]
    p = a["extras"]["pima_check"]
    rows = []
    for label, r in p["models"].items():
        for where in ("nhanes_test", "nhanes_test_women", "pima"):
            rows.append([label, where, f(r[where]["n"]), f(r[where]["positives"]),
                         ci(r[where]["roc_auc"]), ci(r[where]["pr_auc"])])  # fmt: skip
    out += [
        f"**Pima check - {p['label']}.** A logistic regression on {', '.join(p['features'])} "
        "only, tuned on TRAIN; one per NHANES label; scored against the NHANES label on the "
        f"test cycle and against Pima `Outcome` (OGTT diabetes). Pima complete cases "
        f"{f(p['pima_complete_cases'])} of {f(p['pima_rows'])} ({f(p['pima_positives'])} "
        "positive). Discrimination only; the label, population and prevalence differ, so "
        "calibration is not comparable.",
        "",
        *table(["NHANES label", "Scored on", "n", "Positives", "ROC-AUC", "PR-AUC"], rows),
    ]
    return out


def _module_b_extras(b: dict[str, Any]) -> list[str]:
    out = ["### Module B extras", ""]
    shift = b["extras"]["bp_method_shift"]
    out += [f"**BP-method shift.** {shift['why']}.", ""]
    rows = []
    for ds, d in shift["datasets"].items():
        for r in d["bp_method"]:
            rows.append([ds, r["split"], r["bp_method"], f(r["n"])])
    out += table(["Dataset", "Split", "BP method", "n"], rows)
    rows = []
    for ds, d in shift["datasets"].items():
        for v, s in d["variables"].items():
            for split in ("train", "test"):
                x = s[split]
                rows.append([ds, v, split, f(x["n"]), f(x["mean"], 2), f(x["sd"], 2),
                             f(x["q25"], 1), f(x["median"], 1), f(x["q75"], 1)])  # fmt: skip
    out += table(["Dataset", "Variable", "Split", "n", "Mean", "SD", "Q1", "Median", "Q3"], rows)
    rows = []
    for name, v in b["no_bp_variants"].items():
        parent = b["models"][v["parent"]]
        d = v["paired_parent_minus_variant"]["difference"]
        rows.append([f"`{name}`", f"`{v['parent']}`",
                     ci(parent["test"]["discrimination"]["roc_auc"]),
                     ci(v["test"]["discrimination"]["roc_auc"]), ci(d["roc_auc"], 4),
                     f(parent["test"]["calibration"]["slope"], 2),
                     f(v["test"]["calibration"]["slope"], 2)])  # fmt: skip
    out += [
        "**No-BP variants (pre-registered; trained on TRAIN, thresholds on VALIDATION).** "
        "Paired difference = selected parent minus variant, calibrated probabilities. Reported "
        "only; never used to switch models.",
        "",
        *table(["Variant", "Parent", "Parent test ROC-AUC", "Variant test ROC-AUC",
                "Paired difference", "Parent slope", "Variant slope"], rows),  # fmt: skip
    ]
    s = b["extras"]["survival_exploratory"]
    fu = s["followup_months"]
    out += [
        f"**Exploratory CV-mortality Cox model - {s['status']}.** Test n = {f(s['n'])}, "
        f"cardiovascular deaths = {f(s['events'])}, follow-up median {f(fu['median'], 0)} months "
        f"(Q1 {f(fu['q25'], 0)}, Q3 {f(fu['q75'], 0)}). C-index "
        + (ci(s["c_index"]) if s.get("c_index") else s.get("note", "n/a"))
        + f" (validation {ci(s['validation_c_index_stored'])}). 60-month calibration: "
        f"{s['horizon_calibration']}",
        "",
    ]
    return out


def _module_c_extras(c: dict[str, Any]) -> list[str]:
    m = c["models"]["readmit_30d"]
    rows = []
    val = {t["tier"]: t for t in m["tiers"]["validation"]}
    for t in m["tiers"]["test"]:
        v = val.get(t["tier"], {})
        rows.append([t["name"], f(t["n"]), pct(t["share"]), f(t["positives"]),
                     f(t["observed_rate"]), f(t["ppv_at_or_above"]),
                     f(v.get("observed_rate"))])  # fmt: skip
    vop = m["validation_operating_points"]
    rows2 = []
    for name, op in m["test"]["operating_points"].items():
        v = vop[name]
        rows2.append([name, f(v["sensitivity"]), f(op["sensitivity"]), f(v["ppv"]), f(op["ppv"]),
                      pct(v["flagged_share"]), pct(op["flagged_share"]),
                      f(v.get("lift"), 2), f(op.get("lift"), 2)])  # fmt: skip
    return [
        "### Module C extras",
        "",
        "**Operating points, validation vs test** (thresholds unchanged):",
        "",
        *table(["Point", "Sens val", "Sens test", "PPV val", "PPV test", "Flagged val",
                "Flagged test", "Lift val", "Lift test"], rows2),  # fmt: skip
        f"**Three presentation tiers on test** (prevalence {pct(m['test']['prevalence'])}):",
        "",
        *table(["Tier", "n", "Share", "Readmitted", "Observed rate", "PPV at or above",
                "Validation observed rate"], rows),  # fmt: skip
    ]


WHAT_IT_SHOWS = {
    "A": (
        "**What this does and does not show.** It shows how well a screening estimate built "
        "from survey answers and body measurements ranks participants by HbA1c-defined risk in "
        "a later NHANES cycle (2021-2023) that played no part in training, tuning or threshold "
        "choice. It does not show diagnostic accuracy: the label is a single HbA1c measurement, "
        "not a clinical diagnosis. NHANES is cross-sectional, so nothing here validates future "
        "risk. The test cycle is one time period from the same survey programme, not a "
        "different health system; the Pima check uses three shared variables only and is a "
        "sanity check, not external validation. Survey-weighted numbers are point estimates "
        "without design-based uncertainty."
    ),
    "B": (
        "**What this does and does not show.** It shows how strongly each complication "
        "indicator is associated with a diagnosed patient's profile in a later NHANES cycle "
        "(2017-2018; neuropathy: a held-out split of 1999-2004, so not a later period). The "
        "labels are cross-sectional (present at the survey visit), so these are associations, "
        "not predictions of future complications. The kidney result that supports a claim is "
        "the reduced model without BUN and uric acid; the full model partly measures kidney "
        "function directly. The eye model was a weak signal on validation. The test cycle "
        "measured BP with a different method, which is why the no-BP variants are shown. The "
        "survival model is exploratory and is not used for any claim."
    ),
    "C": (
        "**What this does and does not show.** It shows how the readmission model ranks "
        "encounters of patients it never saw, from the same hospital database and period "
        "(UCI Diabetes 130-US hospitals, 1999-2008), with every bootstrap resampling patients. "
        "It is a patient-held-out split, not a temporal or external validation, and it says "
        "nothing about other hospitals, later years or coding systems. Discrimination is "
        "modest, so the operating points trade many false alerts for sensitivity. The tiers "
        "are presentation bands between two thresholds fixed on validation."
    ),
}


#: Headline order and wording: (module key, model name, title, what it means, what it does not).
#: ``{...}`` fields are filled from the test results; no number is typed here.
HEADLINES: list[tuple[str, str, str, str, str]] = [
    (
        "A", "elevated_risk", "Module A - elevated HbA1c (>= 5.7%)",
        "Survey answers and body measurements rank adults without diagnosed diabetes by how "
        "likely a single HbA1c is >= 5.7%: {sens} of such adults were flagged, and {ppv} of "
        "flagged adults had one (prevalence {prev}).",
        "It does not diagnose prediabetes or predict future diabetes: the label is one HbA1c "
        "measurement in cross-sectional survey data.",
    ),
    (
        "A", "undiagnosed_diabetes", "Module A - lab-test suggestion (HbA1c >= 6.5%)",
        "As a prompt to consider an HbA1c or fasting glucose test, it flags {flag} of adults "
        "and includes {sens} of those whose HbA1c was >= 6.5%.",
        "It is not a diabetes prediction: only {ppv} of flagged adults had an HbA1c in that "
        "range.",
    ),
    (
        "B", "kidney_reduced", "Module B - kidney disease indicator (reduced model, no BUN / "
        "uric acid)",
        "Among adults with diagnosed diabetes, the profile is associated with ACR >= 30 mg/g or "
        "eGFR < 60 at the same visit: {sens} of those with the indicator were flagged, PPV "
        "{ppv}. The full model with BUN scores {kidney_full} but partly measures kidney "
        "function itself.",
        "It is a cross-sectional association, not a forecast of kidney disease, and no "
        "substitute for ACR / eGFR testing.",
    ),
    (
        "B", "cardiovascular", "Module B - cardiovascular disease (self-reported)",
        "The profile is associated with a self-reported history of cardiovascular disease: "
        "{sens} of those reporting it were flagged, PPV {ppv}.",
        "It does not predict future cardiovascular events; the label is a history reported at "
        "the survey visit.",
    ),
    (
        "B", "eye", "Module B - retinopathy (self-reported)",
        "A weak association: flagging {flag} of patients includes {sens} of those reporting "
        "retinopathy, with PPV {ppv}.",
        "It cannot stand in for an eye examination, and the signal is weak.",
    ),
    (
        "B", "neuropathy", "Module B - peripheral neuropathy (monofilament, 1999-2004)",
        "On a held-out split of the same 1999-2004 survey years, {sens} of those with an "
        "insensate site were flagged, PPV {ppv}. The CI is wide and the validation-to-test "
        "drop ({drop}) was flagged.",
        "It is not a test on a later period and no substitute for a foot examination.",
    ),
    (
        "C", "readmit_30d", "Module C - 30-day readmission",
        "Among discharged inpatients with diabetes (prevalence {prev}), the primary point flags "
        "{flag} and includes {sens} of readmissions (PPV {ppv}, lift {lift}); the capacity "
        "point flags {cap_flag} and includes {cap_sens} (PPV {cap_ppv}, lift {cap_lift}).",
        "Ranking is modest and comes from the same hospital network and years (1999-2008); it "
        "is not a basis for discharge or care decisions.",
    ),
]  # fmt: skip


def _op_text(op: dict[str, Any]) -> str:
    return (
        f"threshold {f(op['threshold'], 4)}: sensitivity {pct(op['sensitivity'])}, "
        f"specificity {pct(op['specificity'])}, PPV {pct(op['ppv'])}, flags "
        f"{pct(op['flagged_share'])}"
    )


def headline_section(results: dict[str, Any]) -> list[str]:
    """One line per primary model: test ROC-AUC (CI), operating point, and plain-language
    meaning. The reduced kidney model is the kidney headline."""
    lines = []
    for key, name, title, means, not_means in HEADLINES:
        m = results.get(key, {}).get("models", {}).get(name)
        if not m:
            continue
        t = m["test"]
        ops = t["operating_points"]
        op = ops["primary"]
        values = {
            "sens": pct(op["sensitivity"]),
            "ppv": pct(op["ppv"]),
            "flag": pct(op["flagged_share"]),
            "prev": pct(t["prevalence"]),
            "lift": f(op.get("lift"), 2),
            "drop": f(m["val_vs_test"]["metrics"]["roc_auc"]["drop"]),
        }
        if "capacity" in ops:
            cap = ops["capacity"]
            values |= {
                "cap_flag": pct(cap["flagged_share"]),
                "cap_sens": pct(cap["sensitivity"]),
                "cap_ppv": pct(cap["ppv"]),
                "cap_lift": f(cap.get("lift"), 2),
            }
        full = results.get("B", {}).get("models", {}).get("kidney")
        values["kidney_full"] = ci(full["test"]["discrimination"]["roc_auc"]) if full else "n/a"
        point = "primary " + _op_text(op)
        if "capacity" in ops:
            point += "; capacity " + _op_text(ops["capacity"])
        lines.append(
            f"- **{title}** (`{m['id']}`): test ROC-AUC {ci(t['discrimination']['roc_auc'])}; "
            f"{point}. *What it means:* {means.format(**values)} *What it does not mean:* "
            f"{not_means.format(**values)}"
        )
    if not lines:
        return []
    return [
        "## Headline results",
        "",
        "Held-out test sets, 95% bootstrap CIs; operating points are the thresholds fixed on "
        "validation. PPV and the share flagged depend on the prevalence in each test set. "
        "Details, subgroups and calibration follow below.",
        "",
        *lines,
        "",
    ]


def _manifest_counts(root: Path | None, complication: str) -> tuple[int, int] | None:
    """(rows, positives) of a Module B test split from SPLITS.json - the manifest written in
    Phase 03, not the split itself."""
    if root is None:
        return None
    path = root / "datasets" / "complications" / "SPLITS.json"
    if not path.exists():
        return None
    entry = json.loads(path.read_text(encoding="utf-8"))["complications"].get(complication)
    if not entry:
        return None
    test = entry.get("splits", {}).get("test", {})
    positives = test.get("positives") or {}
    if "rows" not in test or len(positives) != 1:
        return None
    return int(test["rows"]), int(next(iter(positives.values())))


def deviations_section(results: dict[str, Any], root: Path | None = None) -> list[str]:
    """Where the run departed from the pre-registered plan (configs/evaluation_plan.yaml) or
    the Phase 07 specification. Documented after the run; no result was changed."""
    items = []
    s = results.get("B", {}).get("extras", {}).get("survival_exploratory")
    if s:
        counts = _manifest_counts(root, "cardiovascular_survival")
        if counts:
            rows, pos = counts
            removed = (
                f"The test manifest (SPLITS.json) lists {f(rows)} rows with {f(pos)} deaths; "
                f"{f(rows - s['n'])} rows with zero or missing follow-up were removed by the "
                f"cleaning rule the model was trained with, {f(pos - s['events'])} of them a "
                "death."
            )
            planned = f(pos)
        else:
            removed = "Rows with zero or missing follow-up were removed by the training rule."
            planned = "the planned number of"
        items.append(
            f"- **Survival scored on {f(s['events'])} cardiovascular deaths, not {planned}.** "
            f"The plan stated the test event count from the split manifest. {removed} The "
            f"C-index uses n = {f(s['n'])}. The model is exploratory and supports no claim."
        )
    h = results.get("A", {}).get("extras", {}).get("hba1c_instrument")
    if h:
        v, t = h["validation"], h["test"]
        items.append(
            "- **HbA1c instrument period not identifiable.** The HbA1c instrument changed "
            "during the 2021-2023 test cycle (Tosoh G8 to Bio-Rad D-100), and the dataset card "
            "asks for label consistency across the change to be checked. No stored column "
            "records which instrument measured a sample, and the test set is a single cycle, "
            "so, as recorded in the plan before the run, the HbA1c distribution was compared "
            "between validation and test instead (context only; it cannot separate the "
            "instrument change from population differences): mean "
            f"{f(v['mean'], 2)}% on validation vs {f(t['mean'], 2)}% on test; share >= 5.7% "
            f"{pct(v['share_ge_5_7'])} vs {pct(t['share_ge_5_7'])}; share >= 6.5% "
            f"{pct(v['share_ge_6_5'])} vs {pct(t['share_ge_6_5'])}."
        )
    if s:
        fu = s["followup_months"]
        items.append(
            "- **No 5-year survival calibration.** Follow-up of the 2017-2018 cycle ends "
            f"2019-12-31: median {f(fu['median'], 0)} months (Q1 {f(fu['q25'], 0)}, Q3 "
            f"{f(fu['q75'], 0)}), shorter than the 60-month horizon, so calibration at 60 months "
            "was not evaluated (also recorded in the plan before the run)."
        )
    if not items:
        return []
    return [
        "## Deviations from the pre-registered plan",
        "",
        "Documented after the run. None of them changed a model, threshold or plan item, and "
        "none was acted on by re-running.",
        "",
        *items,
        "",
    ]


def build_report(
    results: dict[str, Any], figures: dict[str, list[str]], root: Path | None = None
) -> str:
    """``root``: project root, used only to read split row/positive counts from SPLITS.json
    (never a test split) for the deviations section."""
    run = results["run"]
    lines = [
        "# GlucoGuard AI - Phase 07 final test evaluation",
        "",
        DISCLAIMER,
        "",
        f"- **Run:** {run['run']} ({run['status']}), started {run['started_at']}; git commit "
        f"`{run.get('git_commit')}`"
        + (" (working tree had changes)" if run.get("git_dirty") else "")
        + ".",
        f"- **Plan:** `{run['plan']}` (sha256 `{run['plan_sha256']}`), pre-registered before any "
        "test split was loaded; see documentation/evaluation_plan.md.",
        "- **Lock:** reports/evaluation/TEST_RUN.json records the hash of every test split and "
        "model file read in this run.",
        "- **Rules:** saved models only (never retrained), thresholds from validation applied "
        "unchanged; no retuning, threshold change or model switch after seeing these results.",
        "",
        *headline_section(results),
        *summary_section(results),
        *deviations_section(results, root),
    ]
    sections = [("A", _module_a_extras), ("B", _module_b_extras), ("C", _module_c_extras)]
    for key, extras in sections:
        mod = results.get(key)
        if not mod:
            continue
        lines += [f"## {mod['title']}", ""]
        for m in mod["models"].values():
            lines += model_section(m, figures)
        for m in mod.get("no_bp_variants", {}).values():
            lines += model_section(m, figures)
        lines += extras(mod)
        lines += [WHAT_IT_SHOWS[key], ""]
    return "\n".join(lines).rstrip() + "\n"


__all__ = ["build_report", "ci", "deviations_section", "f", "headline_section", "pct", "table"]
