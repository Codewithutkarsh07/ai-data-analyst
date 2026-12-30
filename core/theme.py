"""Colours, CSS and HTML blocks shared by the app and the HTML export, so both look the same."""
from __future__ import annotations

import base64
import html

import pandas as pd

from .data import date_freq, group, human

INK = "#1e1b4b"
INDIGO = "#4f46e5"
TEAL = "#0d9488"
MARIGOLD = "#f59e0b"
RANI = "#db2777"
MUTED = "#64668b"
LINE = "#e4e4f2"
CANVAS = "#f5f5fc"
ACCENTS = [INDIGO, TEAL, MARIGOLD, RANI]

FONT_URL = ("https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,700;12..96,800"
            "&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap")
DISPLAY = "'Bricolage Grotesque','Plus Jakarta Sans',system-ui,sans-serif"
BODY = "'Plus Jakarta Sans',system-ui,-apple-system,'Segoe UI',sans-serif"

CSS = f"""
.hero{{position:relative;overflow:hidden;background:{INK};color:#fff;border-radius:20px;padding:30px 34px 34px;
  font-family:{BODY}}}
.hero::after{{content:"";position:absolute;left:0;right:0;bottom:0;height:7px;
  background:linear-gradient(90deg,{MARIGOLD} 0 25%,{RANI} 25% 50%,{TEAL} 50% 75%,{INDIGO} 75%)}}
.hero h1{{font-family:{DISPLAY};font-size:clamp(28px,4vw,44px);font-weight:800;line-height:1.1;margin:0;padding:0;
  color:#fff;letter-spacing:-.02em}}
.hero p{{margin:10px 0 0;color:#c7c6ee;font-size:16px;max-width:62ch}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}}
.chips span{{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.16);border-radius:99px;
  padding:6px 13px;font-size:13px;font-weight:600}}

.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:14px;font-family:{BODY}}}
.kpi{{background:#fff;border:1px solid {LINE};border-top:4px solid var(--c);border-radius:6px 6px 18px 18px;
  padding:16px 18px 12px;min-width:0;color:{INK}}}
.kpi .name{{font-size:13.5px;font-weight:600;color:{MUTED}}}
.kpi .value{{font-family:{DISPLAY};font-size:36px;font-weight:800;line-height:1.15;margin-top:4px}}
.kpi .move{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-height:24px;font-size:12px;color:{MUTED}}}
.kpi .up,.kpi .down{{font-weight:700;border-radius:99px;padding:2px 9px}}
.kpi .up{{background:#dcfce7;color:#166534}} .kpi .down{{background:#ffe4e6;color:#9f1239}}
.kpi .spark{{display:block;width:100%;height:42px;margin-top:8px}}
.kpi .foot{{font-size:12px;color:{MUTED};min-height:18px;margin-top:4px}}

.health{{display:flex;flex-wrap:wrap;align-items:center;gap:18px 40px;background:#fff;border:1px solid {LINE};
  border-radius:18px;padding:16px 24px;font-family:{BODY};color:{INK}}}
.ring{{width:76px;height:76px;border-radius:50%;display:grid;place-items:center;
  background:conic-gradient({TEAL} calc(var(--p)*1%),#e8e8f4 0)}}
.ring b{{width:60px;height:60px;border-radius:50%;background:#fff;display:grid;place-items:center;font-size:15px}}
.health div.stat b{{display:block;font-family:{DISPLAY};font-size:24px;line-height:1.2}}
.health div.stat span{{font-size:12.5px;color:{MUTED}}}

.points{{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px;font-family:{BODY}}}
.point{{display:flex;gap:14px;align-items:flex-start;background:#fff;border:1px solid {LINE};border-radius:14px;
  padding:16px 18px;color:{INK};line-height:1.6;font-size:14.5px}}
.point i{{flex:none;width:30px;height:30px;border-radius:9px;background:var(--c);color:#fff;font-style:normal;
  font-weight:800;display:grid;place-items:center;font-size:14px}}
.issues{{display:grid;gap:12px;font-family:{BODY}}}
.issue{{background:#fff;border:1px solid {LINE};border-left:6px solid var(--c);border-radius:6px 16px 16px 6px;
  padding:14px 20px;color:{INK};line-height:1.6;font-size:14.5px}}
.issue h4{{margin:0;padding:0;font-size:16px;font-family:{BODY};color:{INK}}}
.issue .tag{{font-size:12px;font-weight:700;color:var(--c)}}
.issue p{{margin:4px 0 0}} .issue .proof{{color:{MUTED};font-size:13.5px}}
@media(max-width:640px){{.points{{grid-template-columns:1fr}}.hero{{padding:22px 20px 28px}}}}
"""


def hero(title: str, subtitle: str, chips: list[str]) -> str:
    tags = "".join(f"<span>{html.escape(c)}</span>" for c in chips)
    return (f"<div class='hero'><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p>"
            + (f"<div class='chips'>{tags}</div>" if tags else "") + "</div>")


def health_strip(health: dict) -> str:
    stats = [(f"{health['rows']:,}", "rows"), (f"{health['columns']}", "columns"),
             (f"{health['missing']:,}", f"missing values ({health['missing_pct']}%)"),
             (f"{health['duplicates']:,}", "duplicate rows mili")]
    body = "".join(f"<div class='stat'><b>{v}</b><span>{html.escape(t)}</span></div>" for v, t in stats)
    return (f"<div class='health'><div class='ring' style='--p:{health['score']}'><b>{health['score']}%</b></div>"
            f"<div class='stat'><b>Data health</b><span>saaf aur bhara hua data</span></div>{body}</div>")


def trend(df: pd.DataFrame, date_col: str, column: str, agg: str) -> list[float]:
    """Values over time for a card's small graph."""
    if df.empty or df[date_col].isna().all():
        return []
    freq = date_freq(df[date_col])
    return [float(v) for v in group(df, date_col, column, agg, freq).iloc[:, 1]]


def sparkline(values: list[float], colour: str) -> str:
    """An SVG inside <img>: Streamlit strips inline SVG, and this needs no JavaScript."""
    if len(values) < 2:
        return "<div class='spark'></div>"
    low, high = min(values), max(values)
    span = (high - low) or 1
    points = " ".join(f"{i * 200 / (len(values) - 1):.1f},{38 - 34 * (v - low) / span:.1f}"
                      for i, v in enumerate(values))
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 42' preserveAspectRatio='none'>"
           f"<polygon points='0,42 {points} 200,42' fill='{colour}' opacity='.12'/>"
           f"<polyline points='{points}' fill='none' stroke='{colour}' stroke-width='2.2' "
           f"vector-effect='non-scaling-stroke' stroke-linejoin='round'/></svg>")
    data = base64.b64encode(svg.encode()).decode()
    return f"<img class='spark' alt='' src='data:image/svg+xml;base64,{data}'>"

def kpi_cards(cards: list[dict]) -> str:
    """cards: label, value, change ((pct, period) or None), values (trend), foot."""
    out = []
    for i, card in enumerate(cards):
        colour = ACCENTS[i % len(ACCENTS)]
        move = ""
        if card.get("change"):
            pct, period = card["change"]
            move = (f"<span class='{'up' if pct >= 0 else 'down'}'>{'▲' if pct >= 0 else '▼'} {abs(pct):.1f}%</span>"
                    f"<span>{html.escape(period)}</span>")
        out.append(
            f"<div class='kpi' style='--c:{colour}'><div class='name'>{html.escape(card['label'])}</div>"
            f"<div class='value'>{html.escape(human(card['value']))}</div><div class='move'>{move}</div>"
            f"{sparkline(card.get('values') or [], colour)}<div class='foot'>{html.escape(card.get('foot', ''))}</div></div>")
    return f"<div class='kpis'>{''.join(out)}</div>"


def insights(points: list[str]) -> str:
    colours = [INDIGO, TEAL, "#b45309", RANI]
    items = "".join(f"<div class='point' style='--c:{colours[i % 4]}'><i>{i + 1}</i><div>{html.escape(p)}</div></div>"
                    for i, p in enumerate(points))
    return f"<div class='points'>{items}</div>"


def issues(items: list[dict]) -> str:
    styles = {"High": ("#e11d48", "Turant"), "Medium": ("#b45309", "Is mahine"), "Low": (TEAL, "Baad me")}
    e = html.escape
    out = []
    for f in items:
        colour, when = styles[f["severity"]]
        out.append(f"<div class='issue' style='--c:{colour}'><div class='tag'>{when}, {e(f['area'])}</div>"
                   f"<h4>{e(f['problem'])}</h4><p class='proof'>Saboot: {e(f['evidence'])}</p>"
                   f"<p><b>Solution:</b> {e(f['solution'])}</p><p class='proof'>Target: {e(f['measure'])}</p></div>")
    return f"<div class='issues'>{''.join(out)}</div>"
