"""Validation figures (Plotly): ROC, precision-recall, calibration and subgroup ROC-AUC.

Saved as HTML (Plotly JS loaded from CDN to keep files small) and PNG when a static image
engine (kaleido + Chrome) is available.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import plotly.graph_objects as go
from sklearn.metrics import precision_recall_curve, roc_curve

from shared.utilities.logging_setup import get_logger

if TYPE_CHECKING:
    from modules.early_detection.training.train import LabelResult

log = get_logger(__name__)

# Fixed categorical palette (colour-blind-safe Okabe-Ito order), one colour per model.
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]
LAYOUT = dict(
    template="plotly_white",
    width=760,
    height=560,
    font=dict(size=13),
    legend=dict(yanchor="bottom", y=0.02, xanchor="right", x=0.98),
)


def _save(fig: go.Figure, out_dir: Path, stem: str, png: bool) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / f"{stem}.html"]
    # Fixed div id: identical figures give identical HTML across reruns.
    fig.write_html(paths[0], include_plotlyjs="cdn", full_html=True, div_id=stem)
    if png:
        try:
            fig.write_image(out_dir / f"{stem}.png", scale=2)
            paths.append(out_dir / f"{stem}.png")
        except Exception as exc:  # noqa: BLE001 - PNG is optional (needs kaleido + Chrome)
            log.warning("PNG export skipped for %s: %s", stem, exc)
    return paths


def roc_figure(res: LabelResult) -> go.Figure:
    fig = go.Figure()
    for i, (name, c) in enumerate(res.candidates.items()):
        fpr, tpr, _ = roc_curve(res.y_val, c.val_proba)
        fig.add_trace(
            go.Scatter(
                x=fpr,
                y=tpr,
                mode="lines",
                name=f"{name} (AUC {c.val['roc_auc']:.3f})",
                line=dict(color=PALETTE[i % len(PALETTE)], width=2),
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[0, 1], y=[0, 1], mode="lines", name="chance", line=dict(color="#999", dash="dot")
        )
    )
    fig.update_layout(
        title=f"ROC curves on validation - {res.label} (uncalibrated candidates)",
        xaxis_title="1 - specificity",
        yaxis_title="Sensitivity",
        **LAYOUT,
    )
    return fig


def pr_figure(res: LabelResult) -> go.Figure:
    fig = go.Figure()
    for i, (name, c) in enumerate(res.candidates.items()):
        prec, rec, _ = precision_recall_curve(res.y_val, c.val_proba)
        fig.add_trace(
            go.Scatter(
                x=rec,
                y=prec,
                mode="lines",
                name=f"{name} (AP {c.val['pr_auc']:.3f})",
                line=dict(color=PALETTE[i % len(PALETTE)], width=2),
            )
        )
    prev = res.prevalence["val"]
    fig.add_trace(
        go.Scatter(
            x=[0, 1],
            y=[prev, prev],
            mode="lines",
            name=f"prevalence ({prev:.3f})",
            line=dict(color="#999", dash="dot"),
        )
    )
    layout = dict(LAYOUT, legend=dict(yanchor="top", y=0.98, xanchor="right", x=0.98))
    fig.update_layout(
        title=f"Precision-recall on validation - {res.label} (uncalibrated candidates)",
        xaxis_title="Recall (sensitivity)",
        yaxis_title="Precision (PPV)",
        **layout,
    )
    return fig


def calibration_figure(res: LabelResult) -> go.Figure:
    fig = go.Figure()
    cal = res.calibration
    for i, (key, name) in enumerate(
        [("curve_before", "uncalibrated"), ("curve_after", f"calibrated ({cal['method']})")]
    ):
        rows = cal[key]
        fig.add_trace(
            go.Scatter(
                x=[r["mean_predicted"] for r in rows],
                y=[r["observed"] for r in rows],
                mode="lines+markers",
                name=name,
                text=[f"n={r['n']}" for r in rows],
                hovertemplate="predicted %{x:.3f}<br>observed %{y:.3f}<br>%{text}",
                line=dict(color=PALETTE[i], width=2),
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[0, 1], y=[0, 1], mode="lines", name="perfect", line=dict(color="#999", dash="dot")
        )
    )
    fig.update_layout(
        title=(
            f"Calibration on validation - {res.label} ({res.selected}); Brier "
            f"{cal['val_brier_before']:.4f} -> {cal['val_brier_after']:.4f}"
        ),
        xaxis_title="Mean predicted probability",
        yaxis_title="Observed proportion",
        **dict(LAYOUT, legend=dict(yanchor="top", y=0.98, xanchor="left", x=0.02)),
    )
    return fig


def subgroup_figure(res: LabelResult) -> go.Figure:
    rows = [r for r in res.subgroups if r["roc_auc"] == r["roc_auc"]]  # drop NaN
    overall = res.final["val"]["roc_auc"]
    drop = float(res.metadata["subgroup_check"]["max_auc_drop"])
    labels = [
        f"{r['variable']}: {r['group']}  {r['roc_auc']:.3f} (n={r['n']:,}, pos={r['positives']:,})"
        for r in rows
    ]
    colors = ["#D55E00" if r["flagged"] else "#0072B2" for r in rows]
    fig = go.Figure(
        go.Bar(
            x=[r["roc_auc"] for r in rows],
            y=labels,
            orientation="h",
            marker_color=colors,
            hovertemplate="%{y}<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_vline(x=overall, line=dict(color="#333", dash="dash"))
    fig.add_vline(x=overall - drop, line=dict(color="#D55E00", dash="dot"))
    fig.update_layout(
        title=f"ROC-AUC by subgroup on validation - {res.label} (dashed: overall)",
        xaxis=dict(title="ROC-AUC", range=[0.4, 1.0]),
        yaxis=dict(autorange="reversed"),
        template="plotly_white",
        width=1000,
        height=max(420, 26 * len(rows) + 140),
        margin=dict(l=420),
    )
    return fig


def write_figures(res: LabelResult, out_dir: Path, png: bool = True) -> list[Path]:
    stem = getattr(res, "stem", res.label)  # Module B: two models can share a label
    paths: list[Path] = []
    paths += _save(roc_figure(res), out_dir, f"{stem}_roc", png)
    paths += _save(pr_figure(res), out_dir, f"{stem}_pr", png)
    paths += _save(calibration_figure(res), out_dir, f"{stem}_calibration", png)
    paths += _save(subgroup_figure(res), out_dir, f"{stem}_subgroups", png)
    return paths


__all__ = ["write_figures"]
