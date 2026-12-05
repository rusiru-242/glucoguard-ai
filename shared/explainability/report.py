"""reports/xai/xai_report.md, generated from the Phase 08 output files only.

Every number is read from ``reports/xai/<model>/global_importance.json``,
``reports/xai/survival_cox.json`` and ``reports/xai/latency.json``; the fixed text explains
how to read them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from shared.evaluation.report import f, table
from shared.explainability.display import FeatureDisplay

DISCLAIMER = (
    "> **Research prototype - not a clinical diagnosis tool.** SHAP values describe how each "
    "model uses its inputs. They are not causal effects and say nothing about what would "
    "happen if a value changed."
)

METHOD = [
    "## Method",
    "",
    "- **Data.** Background: a fixed, seeded sample of at most 500 labelled TRAIN rows per model "
    "(row positions and hashes in `models/<module>/<model>/xai_background.json`). Global "
    "summaries: VALIDATION rows. No test split is read; no model is retrained or retuned.",
    "- **Explainers.** Logistic regression: `shap.LinearExplainer` (interventional: "
    "contribution = coefficient x (value - background mean) on the preprocessed columns). "
    "Random forest: `shap.TreeExplainer`, interventional, with the same background.",
    "- **What is explained.** The base model before calibration: log-odds for logistic "
    "regression, probability for the random forest (a forest's log-odds is not additive over "
    "trees, so the probability - the forest's own output - is explained). Sigmoid and isotonic "
    "calibration are monotonic (non-decreasing), so they keep the order of patients and the "
    "direction of every contribution; SHAP values are not in calibrated-probability units.",
    "- **Original features.** One-hot and missing-indicator columns are summed back to the "
    "feature they came from (e.g. every race/ethnicity column -> Race/ethnicity). SHAP values "
    "are additive, so the sum is the feature's total contribution.",
    "- **Additivity.** For every explained row, base value + sum of SHAP values equals the "
    "explained model output within 1e-4; a violation stops the run.",
    "- **Sanity checks.** Permutation importance on all VALIDATION rows (drop in ROC-AUC of "
    "the base model when one original feature is shuffled; 5 seeded shuffles). For logistic "
    "regression also |coefficient x SD of the preprocessed column|, summed per feature. "
    "Agreement = Spearman rank correlation over all features, and the overlap of the top 5.",
    "",
]

READING = [
    "## How to read this report",
    "",
    "- **Mean |SHAP|** ranks features by how much they move the model's output on average, "
    "in either direction. **Mean SHAP** is close to zero by construction (the background is "
    "the average profile).",
    "- **Correlated or derived features share credit.** BMI, waist, waist-to-height ratio and "
    "BMI category carry overlapping information; SHAP splits the credit between them, while "
    "shuffling one of them (permutation) costs little because the others remain. This is the "
    "usual reason for a large rank gap.",
    "- **Permutation importance can be near zero or negative** for a feature the model uses "
    "when the shuffled column changes the ranking of patients very little; small negative "
    "values are noise.",
    "- These are associations inside each model. NHANES labels are cross-sectional and the "
    "readmission data are from 1999-2008; nothing here is a causal or clinical finding.",
    "",
]


def _sgn(x: float | None, d: int = 4) -> str:
    return "n/a" if x is None else f"{x:+.{d}f}"


def _model_section(r: dict[str, Any], display: FeatureDisplay, top: int) -> list[str]:
    space = "log-odds" if r["explained_output"] == "log_odds" else "probability"
    lines = [
        f"### `{r['model_id']}` ({r['role']})",
        "",
        f"{r['classifier']} explained with {r['explainer']} on the {space} scale. Background "
        f"{f(r['background_rows'])} TRAIN rows; SHAP on {f(r['shap_rows'])} of "
        f"{f(r['validation_rows'])} VALIDATION rows; base value {f(r['base_value'], 4)}; largest "
        f"additivity gap {r['max_additivity_gap']:.1e}. Permutation baseline ROC-AUC "
        f"{f(r['permutation']['baseline_roc_auc'])} (base model, all VALIDATION rows).",
        "",
    ]
    has_coef = any(x["std_coef"] is not None for x in r["features"])
    rows = []
    for x in r["features"][:top]:
        row = [
            x["rank"],
            x["name"],
            f(x["mean_abs_shap"], 4),
            _sgn(x["mean_shap"]),
            f"{f(x['permutation_mean'], 4)} ± {f(x['permutation_std'], 4)} "
            f"(#{x['permutation_rank']})",
        ]
        if has_coef:
            row.append(f"{f(x['std_coef'], 3)} (#{x['std_coef_rank']})")
        row.append(f"{100 * x['missing_share']:.1f}%")
        rows.append(row)
    header = ["Rank", "Feature", "Mean abs SHAP", "Mean SHAP", "Permutation ROC-AUC drop"]
    if has_coef:
        header.append("Std. coefficient")
    header.append("Missing")
    lines += table(header, rows)

    a = r["agreement"]
    sp = a["shap_vs_permutation"]
    text = (
        f"**Agreement.** SHAP vs permutation: Spearman {f(sp['spearman'], 2)} over "
        f"{sp['n_features']} features, top-5 overlap {sp['top5_overlap']}/5."
    )
    if a.get("shap_vs_std_coef"):
        sc = a["shap_vs_std_coef"]
        text += (
            f" SHAP vs standardised coefficients: Spearman {f(sc['spearman'], 2)}, top-5 "
            f"overlap {sc['top5_overlap']}/5."
        )
    lines += [text, ""]
    dis = r["disagreements"]
    big = [("permutation", d) for d in dis["permutation"]] + [
        ("std. coefficient", d) for d in dis["std_coef"]
    ]
    if big:
        lines += ["**Large rank gaps** (top 10 in either ranking, ranks differ by >= 5):", ""]
        for kind, d in big:
            other = d.get("permutation_rank", d.get("std_coef_rank"))
            ctx = []
            if d["related"]:
                ctx.append(
                    "related to "
                    + ", ".join(f"{display.name(g)} ({n})" for g, n in d["related"].items())
                )
            if d.get("permutation_within_noise"):
                ctx.append("its permutation drop is within 2 SD of zero (noisy)")
            if d["missing_share"] >= 0.05:
                ctx.append(f"{100 * d['missing_share']:.1f}% missing")
            lines.append(
                f"- {display.name(d['feature'])}: SHAP #{d['shap_rank']}, {kind} #{other}"
                + (f" - {'; '.join(ctx)}." if ctx else ".")
            )
        lines.append("")
    else:
        lines += ["No large rank gaps.", ""]

    if r["subgroups"]:
        rows = []
        for g in r["subgroups"]:
            tops = ", ".join(
                f"{display.name(t['feature'])} ({f(t['mean_abs_shap'], 3)}, overall "
                f"#{t['overall_rank']})"
                for t in g["top"][:5]
            )
            rows.append([g["label"], f(g["n"]), "yes" if g["flagged_phase07"] else "no", tops])
        lines += [
            "**Subgroups (VALIDATION).** Top 5 features by mean |SHAP| inside each subgroup; "
            "'Phase 07 flag' = this model's test ROC-AUC was flagged for the group.",
            "",
            *table(
                ["Subgroup", "n", "Phase 07 flag", "Top features (mean abs SHAP, overall rank)"],
                rows,
            ),
        ]
    links = [n for n in r["figures"] if n.endswith(".html")]
    lines += [
        "Figures: " + ", ".join(f"[{n}]({r['model_id']}/{n})" for n in links),
        "",
    ]
    return lines


def _not_provided_line(e: dict[str, Any]) -> list[str]:
    np_ = e["not_provided"]
    if not np_["features"]:
        return []
    return [
        f"Not provided (left out of the list and text): {', '.join(np_['features'])}; "
        f"{np_['share']:.1f}% of all contributions, net {_sgn(np_['contribution'])}.",
        "",
    ]


def _example_lines(r: dict[str, Any]) -> list[str]:
    out = []
    for name, ex in r["examples"].items():
        e = ex["explanation"]
        out += [
            f"**{name.capitalize()} estimate** (VALIDATION row {ex['validation_row']}, near the "
            f"{100 * ex['quantile']:.0f}th percentile; calibrated probability "
            f"{f(e['probability'], 3)}, base value {f(e['base_value'], 4)} -> model output "
            f"{f(e['model_output'], 4)}):",
            "",
            *table(
                ["Direction", "Feature or group", "Value", "Share", "Contribution"],
                [
                    [
                        i["direction"],
                        i["name"],
                        i["value_display"],
                        f"{i['share']:.1f}%",
                        _sgn(i["contribution"]),
                    ]
                    for i in e["top_increasing"] + e["top_decreasing"]
                ],
            ),
            *_not_provided_line(e),
            f"> {e['text']}",
            "",
        ]
    return out


def build_report(results: list[dict[str, Any]], out_dir: Path, display: FeatureDisplay) -> str:
    top = 10
    lines = ["# GlucoGuard AI - Phase 08 explainable AI (SHAP)", "", DISCLAIMER, "", *METHOD]
    rows = []
    for r in results:
        sp = r["agreement"]["shap_vs_permutation"]
        sc = r["agreement"].get("shap_vs_std_coef")
        rows.append(
            [
                f"`{r['model_id']}`",
                ", ".join(x["name"] for x in r["features"][:5]),
                f(sp["spearman"], 2),
                f"{sp['top5_overlap']}/5",
                f(sc["spearman"], 2) if sc else "n/a",
            ]
        )
    lines += [
        "## Summary: top 5 features per model (mean abs SHAP, VALIDATION)",
        "",
        *table(
            [
                "Model",
                "Top 5 features",
                "Spearman vs permutation",
                "Top-5 overlap",
                "Spearman vs std. coef.",
            ],
            rows,
        ),
        *READING,
        "## Models",
        "",
    ]
    for r in results:
        lines += _model_section(r, display, top)

    cox = out_dir / "survival_cox.json"
    if cox.exists():
        s = json.loads(cox.read_text(encoding="utf-8"))
        rows = [
            [c["name"], f(c["coef"], 3), f(c["hazard_ratio_per_sd"], 2), f(c["p"], 3)]
            for c in s["coefficients"]
        ]
        lines += [
            f"### `{s['model_id']}` (exploratory, no SHAP)",
            "",
            f"Cox model trained on {f(s['events_train'])} cardiovascular deaths; {s['note']}. "
            "Exploratory: not used for any claim, and hazard ratios here are associations "
            "adjusted for the other predictors only.",
            "",
            *table(["Predictor", "Coefficient", "Hazard ratio per SD", "p"], rows),
        ]

    lines += [
        "## Patient-level examples (VALIDATION)",
        "",
        "One higher and one lower estimate per model: the VALIDATION rows nearest the 95th and "
        "5th percentiles of the calibrated probability. Contributions are on the explained "
        "scale of each model (see Method). The same block is returned by the predictors with "
        "`explain=True` (schema: documentation/api/explanation_schema.md).",
        "",
        "Patient-facing items group correlated features (blood pressure, body size, alcohol "
        "use, prior hospital use) and leave out values that were not provided. **Share** is "
        "the item's |contribution| as a percentage of all display-level |contributions| and, "
        "with the direction, is what a UI shows. The contribution column is for research "
        "readers only.",
        "",
    ]
    for r in results:
        lines += [f"### Examples: `{r['model_id']}`", "", *_example_lines(r)]

    lat = out_dir / "latency.json"
    if lat.exists():
        L = json.loads(lat.read_text(encoding="utf-8"))
        rows = [
            [
                x["predictor"],
                x["model"],
                f(x["rows"]),
                f(x["seconds_without"], 3),
                f(x["seconds_with"], 3),
                f(x["seconds_with"] / max(x["rows"], 1) * 1000, 1),
            ]
            for x in L["measurements"]
        ]
        lines += [
            "## Latency with explanations",
            "",
            f"Machine: {L['machine']}. Median of {L['repeats']} runs, model loading excluded, "
            f"explanation workers: {L['n_jobs']}.",
            "",
            *table(
                [
                    "Predictor",
                    "Explained model(s)",
                    "Rows",
                    "Seconds, explain off",
                    "Seconds, explain on",
                    "ms per row, on",
                ],
                rows,
            ),
        ]
    lines += [
        "## Limitations",
        "",
        "- SHAP explains each model, not the biology: a feature can rank high as a proxy (e.g. "
        "payer or race for access to care, or a missing laboratory value for who was tested).",
        "- Missing values contribute through the imputed value and its missing indicator; a "
        "large contribution from 'not provided' describes the training data's missingness "
        "pattern, not the person.",
        "- Contributions are relative to the TRAIN background average; a different reference "
        "population would give different numbers.",
        "- Interventional SHAP treats features as independent when replacing values with "
        "background values, which can create unrealistic combinations for correlated features.",
        "- Module C global summaries use a fixed seeded subsample of VALIDATION for SHAP (see "
        "configs/xai.yaml); permutation importance uses every VALIDATION row.",
        "- Explanations are not validated with users; the plain-language text is a research draft.",
        "",
        "**Research prototype - not for clinical diagnosis.**",
        "",
    ]
    return "\n".join(lines)


__all__ = ["build_report"]
