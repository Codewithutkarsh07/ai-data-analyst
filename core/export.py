"""KPI cards and the standalone HTML export. The Excel report is in excel.py."""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd
import plotly.io as pio

from . import theme
from .charts import chart_table, figure, ordered
from .data import aggregate, human, period_change


def kpi_rows(df: pd.DataFrame, full: pd.DataFrame, kpis: list[dict]) -> list[dict]:
    rows = []
    for k in kpis:
        value = aggregate(df, k["column"], k["agg"])
        overall = aggregate(full, k["column"], k["agg"])
        share = None
        if k["agg"] in {"sum", "count"} and value is not None and overall:
            share = value / overall
        average = None
        if k["agg"] == "sum":
            average = aggregate(df, k["column"], "mean")
        rows.append({"label": k["label"], "value": value, "overall": overall, "share": share, "average": average})
    return rows


def dashboard_cards(df: pd.DataFrame, full: pd.DataFrame, kpis: list[dict], date_col: str | None,
                    filtered: bool) -> list[dict]:
    """Everything a KPI card shows; used by the app and the HTML export."""
    cards = []
    for k, row in zip(kpis, kpi_rows(df, full, kpis)):
        foot = []
        if row["average"] is not None:
            foot.append(f"Average {human(row['average'])} per row")
        if filtered and row["share"] is not None:
            foot.append(f"{row['share']:.1%} of total")
        cards.append({
            "label": row["label"], "value": row["value"], "foot": ", ".join(foot),
            "change": period_change(df, date_col, k["column"], k["agg"]) if date_col else None,
            "values": theme.trend(df, date_col, k["column"], k["agg"]) if date_col else [],
        })
    return cards


PAGE_CSS = f"""
body{{font-family:{theme.BODY};margin:0;background:{theme.CANVAS};color:{theme.INK}}}
.wrap{{max-width:1200px;margin:auto;padding:24px;display:grid;gap:18px}}
.wrap>*{{min-width:0}}
h2{{font-family:{theme.DISPLAY};margin:12px 0 0;font-size:24px}}
.charts{{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}}
.card{{background:#fff;border:1px solid {theme.LINE};border-radius:18px;padding:10px;min-width:0}}
.wide{{grid-column:1/-1}}
small{{color:{theme.MUTED}}}
@media(max-width:860px){{.charts{{grid-template-columns:1fr}}.wrap{{padding:12px}}}}
"""


def to_html(df: pd.DataFrame, full: pd.DataFrame, analysis: dict, health: dict, filters: str,
            date_col: str | None = None,
            problems: list[dict] | None = None) -> bytes:
    e = html.escape
    title = f"{analysis['domain']} Dashboard"
    plots, include_js = [], True
    for spec in ordered(analysis["charts"]):
        fig = figure(df, spec)
        if fig is None:
            continue
        # The Plotly library is embedded once, so the file works without internet.
        wide = " wide" if spec["type"] == "line" else ""
        plots.append(f"<div class='card{wide}'>" + pio.to_html(
            fig, full_html=False, include_plotlyjs=include_js,
            config={"responsive": True, "displaylogo": False}) + "</div>")
        include_js = False

    cards = dashboard_cards(df, full, analysis["kpis"], date_col, bool(filters))
    head = theme.hero(title, f"Report banayi gayi {datetime.now():%d %b %Y, %H:%M}",
                      [f"{len(df):,} of {len(full):,} rows", f"Data health {health['score']}%",
                       f"Filters: {filters or 'koi nahi'}"])
    document = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><link rel="stylesheet" href="{theme.FONT_URL}">
<style>{theme.CSS}{PAGE_CSS}</style></head><body><div class="wrap">
{head}
{theme.kpi_cards(cards)}
<h2>Executive summary</h2>
{theme.insights(analysis['summary'])}
<small>Summary poore data par bani hai; KPI aur charts upar ke filters ke hisaab se hain.</small>
{"<h2>Problems aur solutions</h2>" + theme.issues(problems) if problems else ""}
<h2>Charts</h2>
<div class="charts">{''.join(plots)}</div>
</div></body></html>"""
    return document.encode("utf-8")
