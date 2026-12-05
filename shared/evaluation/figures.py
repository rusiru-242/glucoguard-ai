"""Phase 07 test-evaluation figures (Plotly HTML + PNG), built from the results dict only.

Per selected model: ROC + precision-recall (test), calibration curve (test), decision curve
(test, vs treat-all / treat-none) and subgroup ROC-AUC. Colours: the project's Okabe-Ito order
(fixed per series), with dash patterns as a second encoding; reference lines are grey. Every
figure has a table with the same numbers in the final report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from shared.utilities.logging_setup import get_logger

log = get_logger(__name__)

PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]
DASHES = ["solid", "dash", "dot", "dashdot", "longdash", "longdashdot"]
GREY = "#8c8c8c"
LAYOUT: dict[str, Any] = dict(
    template="plotly_white",
    font=dict(size=13),
    margin=dict(l=70, r=30, t=70, b=60),
)


def save(fig: go.Figure, out_dir: Path, stem: str, png: bool) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.write_html(out_dir / f"{stem}.html", include_plotlyjs="cdn", full_html=True, div_id=stem)
    names = [f"{stem}.html"]
    if png:
        try:
            fig.write_image(out_dir / f"{stem}.png", scale=2)
            names.append(f"{stem}.png")
        except Exception as exc:  # noqa: BLE001 - PNG needs kaleido + Chrome
            log.warning("PNG export skipped for %s: %s", stem, exc)
    return names


def roc_pr_figure(m: dict[str, Any]) -> go.Figure:
    t = m["test"]
    roc, pr = t["curves"]["roc"], t["curves"]["pr"]
    d = t["discrimination"]
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            f"ROC (AUC {d['roc_auc']['estimate']:.3f})",
            f"Precision-recall (AP {d['pr_auc']['estimate']:.3f})",
        ),
    )
    fig.add_trace(
        go.Scatter(x=roc["fpr"], y=roc["tpr"], mode="lines", name="model",
                   line=dict(color=PALETTE[0], width=2)),
        1, 1,
    )  # fmt: skip
    fig.add_trace(
        go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="chance",
                   line=dict(color=GREY, width=1, dash="dash")),
        1, 1,
    )  # fmt: skip
    fig.add_trace(
        go.Scatter(x=pr["recall"], y=pr["precision"], mode="lines", name="model",
                   line=dict(color=PALETTE[0], width=2), showlegend=False),
        1, 2,
    )  # fmt: skip
    fig.add_trace(
        go.Scatter(x=[0, 1], y=[pr["prevalence"]] * 2, mode="lines",
                   name=f"prevalence {pr['prevalence']:.3f}",
                   line=dict(color=GREY, width=1, dash="dot")),
        1, 2,
    )  # fmt: skip
    fig.update_xaxes(title_text="1 - specificity", range=[0, 1], row=1, col=1)
    fig.update_yaxes(title_text="Sensitivity", range=[0, 1.01], row=1, col=1)
    fig.update_xaxes(title_text="Recall (sensitivity)", range=[0, 1], row=1, col=2)
    fig.update_yaxes(title_text="Precision (PPV)", range=[0, 1.01], row=1, col=2)
    fig.update_layout(**LAYOUT, width=1100, height=500, title=f"{m['id']} - TEST discrimination")
    return fig


def calibration_figure(m: dict[str, Any]) -> go.Figure:
    c = m["test"]["calibration"]
    rows = c["curve"]
    top = max([r["mean_predicted"] for r in rows] + [r["observed"] for r in rows] + [0.05])
    lim = min(1.0, top * 1.1)
    pad = 0.02 * lim
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=[0, lim], y=[0, lim], mode="lines", name="perfect calibration",
                   line=dict(color=GREY, width=1, dash="dash"))
    )  # fmt: skip
    fig.add_trace(
        go.Scatter(
            x=[r["mean_predicted"] for r in rows],
            y=[r["observed"] for r in rows],
            mode="lines+markers",
            name="test (10 equal-width bins)",
            line=dict(color=PALETTE[0], width=2),
            marker=dict(size=[max(8, min(22, r["n"] ** 0.5 / 2)) for r in rows]),
            text=[f"n={r['n']}" for r in rows],
            hovertemplate="predicted %{x:.3f}<br>observed %{y:.3f}<br>%{text}<extra></extra>",
        )
    )
    fig.update_layout(
        **LAYOUT,
        width=700,
        height=560,
        title=(
            f"{m['id']} - TEST calibration: slope {c['slope']:.2f}, "
            f"O/E {c['observed_expected_ratio']:.2f}"
        ),
        xaxis_title="Mean predicted risk",
        yaxis_title="Observed rate",
        legend=dict(yanchor="bottom", y=0.02, xanchor="right", x=0.98),
    )
    fig.update_xaxes(range=[-pad, lim + pad])
    fig.update_yaxes(range=[-pad, lim + pad])
    return fig


def decision_curve_figure(m: dict[str, Any]) -> go.Figure:
    rows = m["test"]["decision_curve"]
    x = [r["threshold"] for r in rows]
    fig = go.Figure()
    series = [
        ("model", "model", PALETTE[0], "solid", 2),
        ("treat_all", "treat all", PALETTE[1], "dash", 2),
        ("treat_none", "treat none", GREY, "dot", 1),
    ]
    for key, name, colour, dash, width in series:
        fig.add_trace(
            go.Scatter(x=x, y=[r[key] for r in rows], mode="lines", name=name,
                       line=dict(color=colour, width=width, dash=dash))
        )  # fmt: skip
    ys = [r["model"] for r in rows] + [r["treat_all"] for r in rows]
    lo = max(min(ys), -0.05)
    for name, t in m["thresholds"].items():
        fig.add_vline(x=t, line=dict(color=GREY, width=1), annotation_text=name)
    fig.update_layout(
        **LAYOUT,
        width=800,
        height=520,
        title=f"{m['id']} - TEST decision curve",
        xaxis_title="Threshold probability",
        yaxis_title="Net benefit",
        legend=dict(yanchor="top", y=0.98, xanchor="right", x=0.98),
    )
    fig.update_yaxes(range=[lo, max(ys) * 1.1 + 1e-3])
    return fig


def subgroup_figure(m: dict[str, Any]) -> go.Figure:
    rows = [r for r in m["subgroups"] if r["roc_auc"] is not None and r["roc_auc"] == r["roc_auc"]]
    overall = m["test"]["discrimination"]["roc_auc"]["estimate"]
    labels = [f"{r['variable']}: {r['group']} (n={r['n']}, pos={r['positives']})" for r in rows]
    colours = [
        PALETTE[5] if r["flagged"] else (GREY if r["too_few_positives"] else PALETTE[0])
        for r in rows
    ]
    fig = go.Figure(
        go.Scatter(
            x=[r["roc_auc"] for r in rows],
            y=labels,
            mode="markers",
            marker=dict(size=10, color=colours, symbol=[
                "x" if r["flagged"] else ("circle-open" if r["too_few_positives"] else "circle")
                for r in rows
            ]),
            name="subgroup ROC-AUC",
            hovertemplate="%{y}<br>ROC-AUC %{x:.3f}<extra></extra>",
        )
    )  # fmt: skip
    fig.add_vline(x=overall, line=dict(color=GREY, width=1, dash="dash"),
                  annotation_text=f"overall {overall:.3f}")  # fmt: skip
    fig.update_layout(
        **LAYOUT,
        width=900,
        height=max(400, 28 * len(rows) + 140),
        title=(
            f"{m['id']} - TEST ROC-AUC by subgroup<br><sup>x = flagged (> 0.05 below overall, "
            ">= 30 positives); open circle = < 30 positives (never flagged)</sup>"
        ),
        xaxis_title="ROC-AUC",
        showlegend=False,
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def model_figures(m: dict[str, Any], out_dir: Path, png: bool) -> list[str]:
    stem = m["id"].replace(".", "__")
    out: list[str] = []
    out += save(roc_pr_figure(m), out_dir, f"{stem}_roc_pr", png)
    out += save(calibration_figure(m), out_dir, f"{stem}_calibration", png)
    out += save(decision_curve_figure(m), out_dir, f"{stem}_decision_curve", png)
    out += save(subgroup_figure(m), out_dir, f"{stem}_subgroups", png)
    return out


__all__ = ["model_figures", "save"]
