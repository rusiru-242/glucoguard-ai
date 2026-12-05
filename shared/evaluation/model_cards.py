"""Model cards (Mitchell et al. 2019 format) for every selected model, from the results dict.

Numbers come from the test results; the fixed text per model states intended use, uses it is
not meant for, data, limitations and ethical considerations. Research prototype only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shared.evaluation.report import ci, f, pct, table

FOOTER = "**Research prototype - not for clinical diagnosis.**"

CARD_TEXT: dict[str, dict[str, str]] = {
    "A": {
        "intended": (
            "Research and teaching: estimate, for an adult without diagnosed diabetes, whether "
            "their survey answers and measurements resemble those of people with an elevated "
            "HbA1c, as a prompt to consider a laboratory test."
        ),
        "not_intended": (
            "Diagnosing diabetes or prediabetes; replacing HbA1c / glucose testing; deciding "
            "treatment; people under 20, pregnant people or people already diagnosed or on "
            "diabetes medication; any population other than the US civilian non-institutional "
            "population sampled by NHANES."
        ),
        "data": (
            "NHANES 2011-2018 (train / validation, stratified 80/20) and the held-out 2021-2023 "
            "cycle (test). Label from a single HbA1c measurement (>= 5.7% elevated risk; "
            ">= 6.5% for the lab-test prompt). Glucose, HbA1c, insulin, eGFR and all diabetes "
            "questions are excluded as inputs."
        ),
        "limitations": (
            "Cross-sectional survey data: no validation of future risk. One HbA1c measurement "
            "is not a diagnosis. Age is top-coded at 80. The 2021-2023 cycle used a different "
            "BP method and a redesigned questionnaire. Survey-weighted results are point "
            "estimates only."
        ),
        "ethics": (
            "Race/ethnicity is an input because it is associated with HbA1c in NHANES; it is "
            "not a biological cause, and subgroup performance is reported so gaps are visible. "
            "False reassurance (false negatives) is the main harm, so the threshold targets "
            "high sensitivity at the cost of many false positives."
        ),
    },
    "B": {
        "intended": (
            "Research: describe how strongly a diagnosed patient's profile is associated with "
            "a complication indicator in NHANES data."
        ),
        "not_intended": (
            "Diagnosing or screening for the complication; predicting whether it will develop; "
            "deciding referral or treatment; people without diagnosed diabetes."
        ),
        "data": (
            "NHANES adults with diagnosed diabetes. Kidney, cardiovascular and eye: 2011-2016 "
            "train / validation, 2017-2018 test. Neuropathy: 1999-2004 monofilament exam, "
            "stratified 64/16/20 split."
        ),
        "limitations": (
            "Labels are present at the survey visit (cross-sectional): associations, not "
            "forecasts. Self-reported cardiovascular disease and retinopathy. Small test sets "
            "give wide confidence intervals. The 2017-2018 cycle measured BP oscillometrically "
            "while training used auscultation."
        ),
        "ethics": (
            "Outputs could be misread as a diagnosis; the interface must show the disclaimer. "
            "Subgroup results are reported, including groups too small to judge."
        ),
    },
    "C": {
        "intended": (
            "Research: rank hospitalised patients with diabetes at discharge by estimated "
            "30-day readmission risk, to study how a follow-up list could be prioritised."
        ),
        "not_intended": (
            "Deciding discharge, treatment or access to care; use outside the source hospital "
            "network or period; patients discharged to hospice or who died."
        ),
        "data": (
            "UCI Diabetes 130-US hospitals (1999-2008), encounters split 70/15/15 by patient, "
            "so no patient appears in more than one split. Label: readmitted within 30 days."
        ),
        "limitations": (
            "Modest discrimination. Patient-held-out split from the same period and network, "
            "not a temporal or external validation. Readmissions outside the network are not "
            "observed. Diagnoses are ICD-9 groups."
        ),
        "ethics": (
            "Payer and race are inputs; models of utilisation can encode access to care rather "
            "than need, so ranking should not reduce care for low-scored patients. Subgroup "
            "results are reported."
        ),
    },
}


def card(m: dict[str, Any], figures: list[str]) -> str:
    text = CARD_TEXT[m["module"]]
    t = m["test"]
    d = t["discrimination"]
    c = t["calibration"]
    ops = []
    for name, op in t["operating_points"].items():
        ops.append(
            [name, f(op["threshold"], 4), ci(op["ci"]["sensitivity"]),
             ci(op["ci"]["specificity"]), ci(op["ci"]["ppv"]), ci(op["ci"]["npv"]),
             pct(op["flagged_share"])]
        )  # fmt: skip
    vt = m["val_vs_test"]["metrics"]["roc_auc"]
    flagged = m["flagged_subgroups"]
    small = [f"{r['variable']}={r['group']}" for r in m["subgroups"] if r["too_few_positives"]]
    lines = [
        f"# Model card: `{m['id']}`",
        "",
        FOOTER,
        "",
        "## Model details",
        "",
        f"- Module {m['module']}, label `{m['label']}`"
        + (f", role: {m['role']}" if m.get("role") else ""),
        f"- Model: {m['selected_model']} with {m['calibration_method']} calibration",
        f"- Version: `{m['version']}`",
        "- Thresholds (chosen on validation, unchanged on test): "
        + ", ".join(f"{k} {f(v, 4)}" for k, v in m["thresholds"].items()),
        "",
        "## Intended use",
        "",
        text["intended"],
        "",
        "## Not intended for",
        "",
        text["not_intended"],
        "",
        "## Data",
        "",
        text["data"],
        f" Test set: n = {f(t['n'])}, positives = {f(t['positives'])} "
        f"(prevalence {pct(t['prevalence'])}).",
        "",
        "## Metrics (held-out test set, 95% bootstrap CIs)",
        "",
        f"- ROC-AUC {ci(d['roc_auc'])}; PR-AUC {ci(d['pr_auc'])}; Brier {f(t['brier'], 4)}",
        f"- Validation ROC-AUC {f(vt['validation'])}; drop to test {f(vt['drop'])} "
        f"({f(vt['low'])} to {f(vt['high'])})"
        + (" - **flagged (> 0.05)**" if m["val_vs_test"]["roc_auc_drop_flagged"] else ""),
        f"- Calibration: observed/expected {f(c['observed_expected_ratio'], 2)}, slope "
        f"{f(c['slope'], 2)}, largest bin error {f(c['max_bin_error'])}"
        + (
            f" - flags: {'; '.join(t['calibration_flags'])}"
            if t["calibration_flags"]
            else " - no calibration flags"
        ),
        "",
        *table(["Operating point", "Threshold", "Sensitivity", "Specificity", "PPV", "NPV",
                "Flagged"], ops),  # fmt: skip
        "## Subgroups",
        "",
        "Flagged (ROC-AUC > 0.05 below overall with >= 30 positives): "
        + (", ".join(f"`{g}`" for g in flagged) if flagged else "none")
        + ".",
        "",
        "Groups with fewer than 30 positives (reported, not judged): "
        + (", ".join(f"`{g}`" for g in small) if small else "none")
        + ".",
        "",
        "Full table: reports/evaluation/final_evaluation_report.md.",
        "",
        "## Limitations",
        "",
        text["limitations"],
        "",
        "## Ethical considerations",
        "",
        text["ethics"],
        "",
    ]
    links = [n for n in figures if n.endswith(".html")]
    if links:
        lines += ["## Figures", "", *[f"- [{n}](../figures/{n})" for n in links], ""]
    lines += [FOOTER, ""]
    return "\n".join(lines)


def write_model_cards(
    models: list[dict[str, Any]], figures: dict[str, list[str]], out_dir: Path
) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    names = []
    for m in models:
        name = f"{m['id']}.md"
        (out_dir / name).write_text(card(m, figures.get(m["id"], [])), encoding="utf-8")
        names.append(name)
    return names


__all__ = ["CARD_TEXT", "card", "write_model_cards"]
