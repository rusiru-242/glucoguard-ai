"""Global SHAP figures (Plotly HTML + PNG) on VALIDATION: bar, beeswarm and dependence plots.

Same style as the Phase 07 figures: Okabe-Ito blue for the main series, grey references, one
colour scale (blue -> orange) for feature value in the beeswarm. Every figure's numbers are also
in global_importance.json and the report tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from shared.evaluation.figures import GREY, LAYOUT, PALETTE, save
from shared.explainability.display import FeatureDisplay
from shared.explainability.explainer import Explanation

MAX_POINTS = 2000  # per beeswarm row / dependence plot (seeded subsample, display only)
VALUE_SCALE = [[0.0, "#0072B2"], [0.5, "#d9d9d9"], [1.0, "#E69F00"]]


def _space(expl: Explanation) -> str:
    return "log-odds" if expl.output_space == "log_odds" else "probability"


def bar_figure(
    expl: Explanation, order: list[str], display: FeatureDisplay, title: str
) -> go.Figure:
    m = np.abs(expl.frame()[order]).mean()
    fig = go.Figure(
        go.Bar(
            x=m.to_numpy(),
            y=[display.name(f) for f in order],
            orientation="h",
            marker=dict(color=PALETTE[0]),
            hovertemplate="%{y}<br>mean |SHAP| %{x:.4f}<extra></extra>",
        )
    )
    fig.update_layout(
        **LAYOUT,
        width=850,
        height=max(400, 30 * len(order) + 140),
        title=f"{title} - mean |SHAP| on VALIDATION ({_space(expl)})",
        xaxis_title=f"mean |SHAP value| ({_space(expl)})",
        showlegend=False,
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def _scaled(values: pd.Series) -> np.ndarray | None:
    v = pd.to_numeric(values, errors="coerce").astype(float)
    if v.notna().sum() < 2:
        return None
    lo, hi = np.nanpercentile(v, 5), np.nanpercentile(v, 95)
    if hi <= lo:
        return None
    return np.clip((v.to_numpy() - lo) / (hi - lo), 0, 1)


def beeswarm_figure(
    expl: Explanation,
    order: list[str],
    display: FeatureDisplay,
    title: str,
    numeric: set[str],
    seed: int,
) -> go.Figure:
    rng = np.random.default_rng(seed)
    n = len(expl)
    idx = np.sort(rng.choice(n, MAX_POINTS, replace=False)) if n > MAX_POINTS else np.arange(n)
    frame = expl.frame().iloc[idx]
    X = expl.X.iloc[idx]
    fig = go.Figure()
    for k, f in enumerate(order):
        y = k + rng.uniform(-0.3, 0.3, len(idx))
        scaled = _scaled(X[f]) if f in numeric else None
        name = display.name(f)
        hover = [display.value_text(f, v) for v in X[f]]
        marker: dict[str, Any] = dict(size=4, opacity=0.6)
        if scaled is None:
            marker["color"] = GREY
        else:
            marker.update(
                color=np.where(np.isnan(scaled), 0.5, scaled),
                colorscale=VALUE_SCALE,
                cmin=0,
                cmax=1,
                showscale=k == 0,
                colorbar=dict(
                    title="feature value", tickvals=[0, 1], ticktext=["low", "high"], len=0.5
                ),
            )
        fig.add_trace(
            go.Scattergl(
                x=frame[f].to_numpy(),
                y=y,
                mode="markers",
                marker=marker,
                name=name,
                text=hover,
                hovertemplate=f"{name}: %{{text}}<br>SHAP %{{x:.4f}}<extra></extra>",
                showlegend=False,
            )
        )
    fig.add_vline(x=0, line=dict(color=GREY, width=1))
    fig.update_layout(
        **LAYOUT,
        width=950,
        height=max(450, 34 * len(order) + 160),
        title=(
            f"{title} - SHAP values on VALIDATION ({_space(expl)})<br><sup>one point per person; "
            "colour = feature value (numeric features; grey = categorical)</sup>"
        ),
        xaxis_title=f"SHAP value ({_space(expl)}): right = higher estimated risk",
    )
    fig.update_yaxes(
        tickvals=list(range(len(order))),
        ticktext=[display.name(f) for f in order],
        autorange="reversed",
    )
    return fig


def dependence_figure(
    expl: Explanation, feature: str, display: FeatureDisplay, title: str, numeric: bool, seed: int
) -> go.Figure:
    rng = np.random.default_rng(seed)
    n = len(expl)
    idx = np.sort(rng.choice(n, MAX_POINTS, replace=False)) if n > MAX_POINTS else np.arange(n)
    x = expl.X[feature].iloc[idx]
    s = expl.frame()[feature].iloc[idx].to_numpy()
    name = display.name(feature)
    unit = display.unit(feature)
    fig = go.Figure()
    if numeric:
        xv = pd.to_numeric(x, errors="coerce").astype(float).to_numpy()
        ok = ~np.isnan(xv)
        fig.add_trace(
            go.Scattergl(
                x=xv[ok],
                y=s[ok],
                mode="markers",
                name="provided",
                marker=dict(size=5, color=PALETTE[0], opacity=0.5),
            )
        )
        if (~ok).any():
            fig.add_trace(
                go.Box(
                    y=s[~ok],
                    x0="not provided",
                    name=f"not provided (n={int((~ok).sum())})",
                    marker=dict(color=PALETTE[1]),
                    xaxis="x2",
                    boxpoints="all",
                    jitter=0.4,
                )
            )
            fig.update_layout(
                xaxis=dict(domain=[0, 0.85]), xaxis2=dict(domain=[0.88, 1], showticklabels=False)
            )
        xaxis_title = f"{name} ({unit})" if unit else name
    else:
        cats = pd.Series(x).astype("string").fillna("not provided")
        for k, c in enumerate(sorted(cats.unique())):
            mask = (cats == c).to_numpy()
            fig.add_trace(
                go.Box(
                    y=s[mask],
                    name=f"{display.value_text(feature, c)} (n={int(mask.sum())})",
                    marker=dict(color=PALETTE[k % len(PALETTE)]),
                    boxpoints=False,
                )
            )
        xaxis_title = name
    fig.add_hline(y=0, line=dict(color=GREY, width=1, dash="dash"))
    fig.update_layout(
        **LAYOUT,
        width=850,
        height=520,
        title=f"{title} - SHAP dependence: {name} (VALIDATION)",
        xaxis_title=xaxis_title,
        yaxis_title=f"SHAP value ({_space(expl)})",
        showlegend=not numeric,
    )
    return fig


def global_figures(
    expl: Explanation,
    order: list[str],
    display: FeatureDisplay,
    title: str,
    numeric: set[str],
    out_dir: Path,
    dependence_top: int,
    seed: int,
    png: bool,
) -> list[str]:
    names: list[str] = []
    names += save(bar_figure(expl, order, display, title), out_dir, "shap_bar", png)
    names += save(
        beeswarm_figure(expl, order, display, title, numeric, seed), out_dir, "shap_beeswarm", png
    )
    for k, f in enumerate(order[:dependence_top], start=1):
        fig = dependence_figure(expl, f, display, title, f in numeric, seed)
        names += save(fig, out_dir, f"dependence_{k}_{f}", png)
    return names


__all__ = ["bar_figure", "beeswarm_figure", "dependence_figure", "global_figures"]
