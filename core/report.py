"""The detailed report: problems, solutions and explanations, all computed with pandas.

Nothing here calls an AI, so every number can be traced back to the data.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .charts import chart_table
from .data import BLANK, RATE_NAME, Dataset, aggregate, group, human, period_change

SEVERITY = {"High": 0, "Medium": 1, "Low": 2}
# Status words that mean money or work is stuck or lost.
BAD_STATUS = re.compile(r"return|cancel|reject|fail|pending|overdue|unpaid|due|bounce|lost|resign|left|inactive|"
                        r"out of stock|\blow\b|damage|refund|defaul|delay", re.I)
AGG_WORDS = {"sum": "saari values ka jod", "mean": "average (jod ÷ ginti)", "count": "entries ki ginti",
             "nunique": "alag-alag values ki ginti", "median": "beech ki value", "min": "sabse chhoti value",
             "max": "sabse badi value"}


def main_metric(ds: Dataset, analysis: dict) -> tuple[str, str]:
    """The number the business cares most about: the first summed or averaged KPI."""
    for k in analysis["kpis"]:
        if k["column"] != "*" and ds.kinds.get(k["column"]) == "numeric" and k["agg"] in {"sum", "mean"}:
            return k["column"], k["agg"]
    return "*", "count"


def _name(column: str) -> str:
    return "records" if column == "*" else column


def _segments(ds: Dataset, limit: int = 6) -> list[str]:
    cols = [c for c in ds.of_kind("categorical") if ds.df[c].nunique() > 1]
    return sorted(cols, key=lambda c: (ds.df[c].nunique() > 50, ds.df[c].nunique()))[:limit]


def segment_tables(ds: Dataset, df: pd.DataFrame, metric: str, agg: str) -> list[tuple[str, pd.DataFrame]]:
    out = []
    for col in _segments(ds):
        keys = df[col].fillna(BLANK)
        table = keys.value_counts().rename("Entries").to_frame()
        if metric != "*":
            grouped = df[metric].groupby(keys)
            table["Total"] = grouped.sum(min_count=1)
            table["Average"] = grouped.mean()
        base = "Total" if metric != "*" and agg == "sum" else "Average" if metric != "*" else "Entries"
        whole = table["Total" if base == "Average" else base].sum()
        table["Share %"] = table["Total" if base == "Average" else base] / whole if whole else np.nan
        table = table.sort_values(base, ascending=False).head(50)
        table.index.name = col
        out.append((col, table.reset_index()))
    return out


def trend_table(ds: Dataset, df: pd.DataFrame, metric: str, agg: str) -> pd.DataFrame | None:
    """Month by month, with the change from the month before."""
    date = next(iter(ds.of_kind("date")), None)
    if not date or df[date].notna().sum() == 0:
        return None
    month = df[date].dt.to_period("M")
    table = df.groupby(month).size().rename("Entries").to_frame()
    if metric != "*":
        table[f"{'Total' if agg == 'sum' else 'Average'} {metric}"] = df[metric].groupby(month).agg(agg)
    value = table.columns[-1]
    table["Change %"] = table[value].pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
    table.insert(0, "Month", table.index.to_timestamp().strftime("%b %Y"))
    return table.reset_index(drop=True).tail(60)


def quality_issues(ds: Dataset, df: pd.DataFrame) -> list[dict]:
    issues: list[dict] = []

    def add(column, issue, count, fix):
        issues.append({"Column": column, "Issue": issue, "Rows": int(count), "Kaise theek karein": fix})

    total = max(len(df), 1)
    for col in df.columns:
        s, kind = df[col], ds.kinds[col]
        missing = int(s.isna().sum())
        if missing:
            add(col, f"Khali values ({missing / total:.1%})", missing,
                "Source me entry compulsory karein; Excel me Data → Data Validation lagayein.")
        present = s.dropna()
        if present.empty:
            continue
        if present.nunique() == 1 and len(present) > 1:
            add(col, "Har row me same value", len(present), "Ye column analysis me kaam ka nahi; hata sakte hain.")
        if kind == "numeric":
            q1, q3 = present.quantile([0.25, 0.75])
            spread = q3 - q1
            if spread > 0:
                odd = present[(present < q1 - 3 * spread) | (present > q3 + 3 * spread)]
                if 0 < len(odd) <= 0.05 * len(present):
                    add(col, f"Bahut alag values (outliers), range {human(odd.min())} se {human(odd.max())}",
                        len(odd), "In rows ko bill/record se match karein: typing galti hai ya asli bada order.")
            negative = int((present < 0).sum())
            if negative:
                add(col, "Negative values", negative, "Check karein ki ye return/credit hai ya galat entry.")
        elif kind == "categorical":
            variants = present.astype(str).groupby(present.astype(str).str.casefold().str.split().str.join(" ")).nunique()
            messy = variants[variants > 1]
            if len(messy):
                add(col, f"Ek naam kai tarah se likha (jaise '{messy.index[0]}')", len(messy),
                    "Dropdown list banayein, ya Excel me =PROPER(TRIM(A2)) se saaf karein.")
        elif kind == "date":
            future = int((present > pd.Timestamp.now() + pd.Timedelta(days=1)).sum())
            if future:
                add(col, "Aane wale time ki date", future, "Date entry check karein (din/mahina ulta to nahi).")
    if ds.health["duplicates"]:
        add("Poori row", "Duplicate rows", ds.health["duplicates"],
            "Har entry ko unique number dein; Excel me Data → Remove Duplicates chalayein.")
    return issues


def findings(ds: Dataset, df: pd.DataFrame, metric: str, agg: str) -> list[dict]:
    """Problems with evidence and a solution, most serious first."""
    out: list[dict] = []

    def add(severity, area, problem, evidence, solution, measure):
        out.append({"severity": severity, "area": area, "problem": problem, "evidence": evidence,
                    "solution": solution, "measure": measure})

    what = _name(metric)
    date = next(iter(ds.of_kind("date")), None)
    change = period_change(df, date, metric, agg) if date else None
    if change and change[0] <= -5:
        add("High" if change[0] <= -15 else "Medium", "Trend", f"{what} pichhle mahine se gir raha hai",
            f"{change[0]:+.1f}% ({change[1]})",
            "Neeche wali segment girawat dekhein; sabse zyada gire segment par is hafte follow-up, offer ya "
            "stock check karein.", f"Agle mahine {what} wapas pichhle mahine ke level par")

    # Which segment caused the fall?
    if change and change[0] < 0 and agg in {"sum", "count"}:
        end = df[date].max()
        start = end.normalize().replace(day=1)
        previous = start - pd.offsets.MonthBegin(1)
        now = df[df[date] >= start]
        before = df[(df[date] >= previous) & (df[date] < min(previous + pd.Timedelta(days=end.day), start))]
        for col in _segments(ds, 3):
            a = group(now, col, metric, agg).set_index(col).iloc[:, 0]
            b = group(before, col, metric, agg).set_index(col).iloc[:, 0]
            diff = a.subtract(b, fill_value=0)
            if len(diff) and diff.min() < 0:
                name = diff.idxmin()
                add("Medium", col, f"'{name}' me sabse badi girawat",
                    f"{what} {human(b.get(name, 0))} se {human(a.get(name, 0))} ho gaya",
                    f"'{name}' ki team/dealer se wajah poochein: stock khatam, price, competition ya follow-up?",
                    f"'{name}' ka {what} 30 din me recover")

    for col in _segments(ds, 8):
        keys = df[col].fillna(BLANK)
        counts = keys.value_counts()
        bad = [v for v in counts.index if BAD_STATUS.search(str(v))]
        for value in bad[:3]:
            share = counts[value] / len(df)
            if share < 0.02:
                continue
            money = ""
            if metric != "*" and agg == "sum":
                money = f", {what} {human(df.loc[keys == value, metric].sum())} atka/gaya"
            add("High" if share >= 0.10 else "Medium", col, f"'{value}' wali entries dhyan maangti hain",
                f"{counts[value]:,} entries ({share:.1%}){money}",
                f"'{value}' list nikaalein, har case ki wajah likhein, aur sabse badi 2 wajah pehle band karein.",
                f"'{value}' ka share {share:.1%} se ghatakar {share / 2:.1%}")

        if bad or metric == "*" or agg != "sum":
            continue
        totals = df[metric].groupby(keys).sum().drop(BLANK, errors="ignore").sort_values(ascending=False)
        whole = totals.sum()
        if len(totals) < 2 or whole <= 0:
            continue
        top_share = totals.iloc[0] / whole
        if top_share >= 0.5:
            add("Medium", col, f"Zyada nirbharta: '{totals.index[0]}' par",
                f"Akela {top_share:.0%} {what}",
                "Doosre aur teesre number wale segment par alag target aur offer rakhein, taaki risk bante.",
                f"'{totals.index[0]}' ka share 50% se neeche")
        if totals.iloc[-1] < totals.mean() * 0.4:
            add("Low", col, f"'{totals.index[-1]}' bahut kamzor",
                f"{what} {human(totals.iloc[-1])}, average segment {human(totals.mean())}",
                "30 din ka test plan banayein; sudhar na ho to us par kharcha/stock kam karein.",
                f"'{totals.index[-1]}' ka {what} 25% upar")

    for issue in quality_issues(ds, df):
        serious = issue["Issue"].startswith("Duplicate") or issue["Rows"] > 0.05 * max(len(df), 1)
        add("Medium" if serious else "Low", "Data quality", f"{issue['Column']}: {issue['Issue']}",
            f"{issue['Rows']:,} rows", issue["Kaise theek karein"], "Agli file me ye issue 0")

    out.sort(key=lambda f: SEVERITY[f["severity"]])
    if not out:
        add("Low", "Overall", "Koi badi problem nahi mili", f"{len(df):,} entries jaanchi",
            "Har mahine yahi report banakar compare karein.", "KPI har mahine stable ya upar")
    return out[:20]


def action_plan(items: list[dict]) -> list[dict]:
    when = {"High": "Is hafte", "Medium": "Is mahine", "Low": "Agle 3 mahine"}
    return [{"#": i, "Kab": when[f["severity"]], "Kya karna hai": f["solution"], "Kis liye": f["problem"],
             "Success kaise pata chalega": f["measure"], "Zimmedar": "", "Status": "Baaki"}
            for i, f in enumerate(items, start=1)]


def kpi_guide(ds: Dataset, df: pd.DataFrame, analysis: dict) -> list[dict]:
    date = next(iter(ds.of_kind("date")), None)
    out = []
    for k in analysis["kpis"]:
        value = aggregate(df, k["column"], k["agg"])
        change = period_change(df, date, k["column"], k["agg"]) if date else None
        meaning = f"'{_name(k['column'])}' ki {AGG_WORDS[k['agg']]}."
        if change is None:
            advice = "Is par monthly target rakhein aur har report me compare karein."
        elif RATE_NAME.search(k["column"]):
            advice = f"{change[0]:+.1f}% ({change[1]}). Price/rate badalne ki wajah check karein."
        elif change[0] >= 0:
            advice = f"Badh raha hai: {change[0]:+.1f}% ({change[1]}). Jo kaam kar raha hai use dohraayein."
        else:
            advice = f"Gir raha hai: {change[0]:+.1f}% ({change[1]}). Problems & Solutions sheet dekhein."
        out.append({"label": k["label"], "value": value, "meaning": meaning, "advice": advice})
    return out


def chart_notes(df: pd.DataFrame, analysis: dict) -> list[dict]:
    """One plain sentence about what each chart shows."""
    out = []
    for spec in analysis["charts"]:
        if df.empty:
            break
        table, title = chart_table(df, spec)
        if table.empty:
            continue
        x, value = table.columns
        high, low = table.loc[table[value].idxmax()], table.loc[table[value].idxmin()]

        def label(v):
            return f"{v:%d %b %Y}" if isinstance(v, pd.Timestamp) else str(v)

        note = (f"Sabse zyada: {label(high[x])} ({human(high[value])}). "
                f"Sabse kam: {label(low[x])} ({human(low[value])}).")
        out.append({"title": title, "note": note})
    return out


def column_guide(ds: Dataset, df: pd.DataFrame) -> list[dict]:
    kinds = {"numeric": "Number", "categorical": "Category", "date": "Date", "text": "Text / ID"}
    out = []
    for col in df.columns:
        s, kind = df[col], ds.kinds[col]
        row = {"Column": col, "Type": kinds[kind], "Bhari hui %": float(s.notna().mean()) if len(df) else 0.0,
               "Alag values": int(s.nunique()), "Sabse kam": "", "Sabse zyada": "", "Average": "", "Total": "",
               "Matlab": ""}
        present = s.dropna()
        if present.empty:
            row["Matlab"] = "Is column me data nahi hai."
        elif kind == "numeric":
            row.update({"Sabse kam": float(present.min()), "Sabse zyada": float(present.max()),
                        "Average": float(present.mean())})
            if not RATE_NAME.search(col):
                row["Total"] = float(present.sum())
            row["Matlab"] = f"Aam value lagbhag {human(present.median())}; aadhi entries isse neeche hain."
        elif kind == "date":
            row.update({"Sabse kam": f"{present.min():%d %b %Y}", "Sabse zyada": f"{present.max():%d %b %Y}"})
            row["Matlab"] = f"Data {(present.max() - present.min()).days + 1} din ka hai."
        elif kind == "categorical":
            top = present.value_counts()
            row["Matlab"] = f"Sabse zyada baar '{top.index[0]}' ({top.iloc[0] / len(present):.0%})."
        else:
            row["Matlab"] = "Pehchaan ya naam wala column; isko jodte nahi."
        out.append(row)
    return out


def correlations(ds: Dataset, df: pd.DataFrame) -> list[dict]:
    cols = [c for c in ds.of_kind("numeric") if df[c].nunique() > 2][:10]
    if len(cols) < 2 or len(df) < 10:
        return []
    matrix = df[cols].corr()
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            r = matrix.loc[a, b]
            if pd.notna(r) and abs(r) >= 0.5:
                pairs.append({"Column 1": a, "Column 2": b, "Rishta (-1 se 1)": round(float(r), 2),
                              "Matlab": ("Ek badhta hai to doosra bhi badhta hai." if r > 0 else
                                         "Ek badhta hai to doosra ghatta hai.")})
    return sorted(pairs, key=lambda p: -abs(p["Rishta (-1 se 1)"]))[:10]


def build(ds: Dataset, df: pd.DataFrame, analysis: dict) -> dict:
    metric, agg = main_metric(ds, analysis)
    problems = findings(ds, df, metric, agg) if len(df) else []
    return {
        "metric": _name(metric),
        "findings": problems,
        "actions": action_plan(problems),
        "kpis": kpi_guide(ds, df, analysis),
        "chart_notes": chart_notes(df, analysis),
        "trend": trend_table(ds, df, metric, agg),
        "segments": segment_tables(ds, df, metric, agg) if len(df) else [],
        "quality": quality_issues(ds, df),
        "columns": column_guide(ds, df),
        "correlations": correlations(ds, df),
    }
