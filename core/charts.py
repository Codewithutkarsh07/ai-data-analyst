"""Plotly figures built from a validated chart spec."""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px

from .data import date_freq, group, human
from .theme import BODY, INK, LINE, MUTED, ACCENTS

PALETTE = [*ACCENTS, "#0ea5e9", "#7c3aed", "#94a3b8"]
FREQ_NAMES = {"D": "daily", "W": "weekly", "M": "monthly", "Y": "yearly"}


def _safe(value) -> str:
    """Plotly renders a few HTML tags in labels, so data text is escaped."""
    return html.escape(str(value), quote=False)


def chart_table(df: pd.DataFrame, spec: dict, bottom: bool = False) -> tuple[pd.DataFrame, str]:
    x, y, agg, kind = spec["x"], spec["y"], spec["agg"], spec["type"]
    title = spec["title"]
    if kind == "line":
        freq = date_freq(df[x])
        return group(df, x, y, agg, freq), f"{title} ({FREQ_NAMES[freq]})"
    table = group(df, x, y, agg)
    value = table.columns[1]
    table = table.sort_values(value, ascending=bottom and kind == "bar")
    if kind == "bar":
        if len(table) > 10:
            title = f"{title} ({'Bottom' if bottom else 'Top'} 10)"
        table = table.head(10)
    elif len(table) > 6:
        rest = pd.DataFrame({x: ["Others"], value: [table[value].iloc[6:].sum()]})
        table = pd.concat([table.head(6), rest], ignore_index=True)
    return table.reset_index(drop=True), title


def figure(df: pd.DataFrame, spec: dict, bottom: bool = False):
    """Return a Plotly figure, or None when there is nothing to draw."""
    if df.empty:
        return None
    table, title = chart_table(df, spec, bottom)
    if table.empty:
        return None
    x, value = table.columns
    plot = table.copy()
    plot.columns = [_safe(x), _safe(value)]
    x, value = plot.columns
    kind = spec["type"]
    if kind != "line":
        plot[x] = plot[x].map(_safe)
    labels = [human(v) for v in plot[value]]
    colour = PALETTE[sum(map(ord, spec["x"])) % 4]
    height = 360

    if kind == "pie" and not ((plot[value] < 0).any() or plot[value].sum() <= 0):
        fig = px.pie(plot, names=x, values=value, hole=0.64, color_discrete_sequence=PALETTE)
        fig.update_traces(textinfo="percent", textposition="outside", marker=dict(line=dict(color="#fff", width=3)),
                          hovertemplate="%{label}<br><b>%{value:,.0f}</b> (%{percent})<extra></extra>")
        fig.add_annotation(text=f"<b>{human(plot[value].sum())}</b><br><span style='font-size:12px'>total</span>",
                           showarrow=False, font=dict(size=24, color=INK))
        fig.update_layout(legend=dict(orientation="h", y=-0.08, x=0.5, xanchor="center"))
    elif kind == "line":
        height = 340
        fig = px.line(plot, x=x, y=value, markers=True)
        fig.update_traces(line=dict(color=colour, width=3, shape="spline", smoothing=0.6),
                          marker=dict(size=8, color="#fff", line=dict(color=colour, width=2.5)),
                          fill="tozeroy", fillcolor=_fade(colour), hovertemplate="%{x|%d %b %Y}<br><b>%{y:,.0f}</b><extra></extra>")
        fig.update_xaxes(showgrid=False, title=None)
        fig.update_yaxes(gridcolor=LINE, title=None, rangemode="tozero", zeroline=False, tickformat="~s")
    else:
        # Horizontal bars keep long names readable; the value sits at the end of each bar.
        fig = px.bar(plot, x=value, y=x, orientation="h")
        shades = [colour] + [_fade(colour, 0.55)] * (len(plot) - 1)
        fig.update_traces(marker=dict(color=shades, cornerradius=7), text=labels, textposition="outside",
                          cliponaxis=False, hovertemplate="%{y}<br><b>%{x:,.0f}</b><extra></extra>")
        low, high = min(0, plot[value].min()), max(0, plot[value].max())
        room = (high - low) * 0.18 or 1
        fig.update_xaxes(visible=False, range=[low - (room if low < 0 else 0), high + room])
        fig.update_yaxes(type="category", autorange="reversed", title=None, ticksuffix="  ")
        height = max(300, 80 + 36 * len(plot))

    fig.update_layout(
        title=dict(text=_safe(title), x=0.01, font=dict(size=17, color=INK)),
        template="plotly_white", height=height, margin=dict(l=8, r=14, t=56, b=10),
        font=dict(family=BODY, color=MUTED, size=13), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor=INK, font=dict(color="#fff", family=BODY)))
    return fig


def _fade(colour: str, alpha: float = 0.14) -> str:
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


def ordered(specs: list[dict]) -> list[dict]:
    """Trend charts first: they are drawn full width."""
    return sorted(specs, key=lambda s: s["type"] != "line")
