"""The full Excel report: dashboard with native charts, explanations, problems, solutions and data."""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
from xlsxwriter.utility import xl_col_to_name

from . import report, theme
from .charts import chart_table, ordered
from .data import Dataset, human

SHEETS = ["Start Here", "Dashboard", "AI Executive Report", "Problems & Solutions", "Action Plan",
          "KPI & Group Summary", "Trends", "Segment Analysis", "Data Quality", "Column Guide", "Cleaned Data"]
ABOUT = {
    "Dashboard": "Ek nazar me KPI cards aur charts.",
    "AI Executive Report": "6-point summary aur (AI on ho to) detail salah.",
    "Problems & Solutions": "Kya gadbad hai, saboot, aur kya karein. Laal = turant.",
    "Action Plan": "Kaam ki list. Zimmedar aur Status aap bharein.",
    "KPI & Group Summary": "Har KPI ka matlab, live Excel formula aur chart ke numbers.",
    "Trends": "Mahine-dar-mahine badlav.",
    "Segment Analysis": "City, product, category jaise har group ka total, average aur hissa.",
    "Data Quality": "Data ki galtiyan aur unko theek karne ka tareeka.",
    "Column Guide": "Har column kya hai aur usme kya hai.",
    "Cleaned Data": "Saaf kiya hua data, filter ke saath.",
}


def build_workbook(ds: Dataset, df: pd.DataFrame, analysis: dict, filters: str, advice: dict | None = None) -> bytes:
    full = report.build(ds, df, analysis)
    buffer = io.BytesIO()
    # strings_to_formulas off: a cell such as "=HYPERLINK(...)" in an upload must stay plain text.
    options = {"strings_to_formulas": False, "strings_to_urls": False, "nan_inf_to_errors": True}
    with pd.ExcelWriter(buffer, engine="xlsxwriter", engine_kwargs={"options": options},
                        datetime_format="dd-mmm-yyyy", date_format="dd-mmm-yyyy") as writer:
        w = _Writer(writer.book)
        # Create every sheet up front so the tab order is fixed.
        sheets = {name: writer.book.add_worksheet(name) for name in SHEETS[:-1]}
        df.to_excel(writer, sheet_name="Cleaned Data", index=False)
        sheets["Cleaned Data"] = writer.sheets["Cleaned Data"]

        _start(w, sheets["Start Here"], ds, df, analysis, full, filters)
        _dashboard(w, sheets["Dashboard"], df, analysis, full)
        _executive(w, sheets["AI Executive Report"], analysis, advice)
        _problems(w, sheets["Problems & Solutions"], full["findings"])
        w.table(sheets["Action Plan"], 0, full["actions"], [5, 16, 70, 45, 36, 18, 12])
        if full["actions"]:
            sheets["Action Plan"].data_validation(1, 6, len(full["actions"]), 6,
                                                  {"validate": "list", "source": ["Baaki", "Chal raha", "Ho gaya"]})
        _kpis(w, sheets["KPI & Group Summary"], df, analysis, full)
        _trends(w, sheets["Trends"], full)
        _segments(w, sheets["Segment Analysis"], full["segments"])
        _quality(w, sheets["Data Quality"], full)
        w.table(sheets["Column Guide"], 0, full["columns"], [26, 12, 12, 12, 16, 16, 14, 16, 60],
                percent={"Bhari hui %"})
        _data(w, sheets["Cleaned Data"], df)
        for name in SHEETS[:-1]:
            sheets[name].hide_gridlines(2)
            sheets[name].set_landscape()
            sheets[name].set_paper(9)
            sheets[name].fit_to_pages(1, 0)
    return buffer.getvalue()


class _Writer:
    def __init__(self, book):
        self.book = book
        self._cache: dict = {}
        base = {"font_name": "Calibri", "valign": "top"}
        cell = {**base, "border": 1, "border_color": "#d9d9ec"}
        self.title = self.fmt(bold=True, font_size=20, font_color=theme.INK)
        self.sub = self.fmt(font_color=theme.MUTED)
        self.bold = self.fmt(bold=True, font_size=13, font_color=theme.INK)
        self.head = self.fmt(**cell, bold=True, font_color="white", bg_color=theme.INK, text_wrap=True)
        self.cell = self.fmt(**cell)
        self.wrap = self.fmt(**cell, text_wrap=True)
        self.number = self.fmt(**cell, num_format="#,##0.00")
        self.integer = self.fmt(**cell, num_format="#,##0")
        self.percent = self.fmt(**cell, num_format="0.0%")
        self.date = self.fmt(**cell, num_format="dd-mmm-yyyy")
        self.severity = {k: self.fmt(**cell, bold=True, bg_color=bg, font_color=fg) for k, bg, fg in
                         (("High", "#ffe4e6", "#9f1239"), ("Medium", "#fef3c7", "#92400e"),
                          ("Low", "#dcfce7", "#166534"))}

    def fmt(self, **props):
        key = tuple(sorted(props.items()))
        if key not in self._cache:
            self._cache[key] = self.book.add_format(props)
        return self._cache[key]

    def value(self, ws, row, col, value, percent=False):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            ws.write_blank(row, col, None, self.cell)
        elif isinstance(value, pd.Timestamp):
            ws.write_datetime(row, col, value.to_pydatetime(), self.date)
        elif isinstance(value, str):
            ws.write_string(row, col, value, self.wrap)
        else:
            number = float(value)
            fmt = self.percent if percent else self.integer if number.is_integer() else self.number
            ws.write_number(row, col, number, fmt)

    def table(self, ws, row, records, widths=None, percent=frozenset()) -> int:
        """Write a list of dicts as a formatted table; returns the next free row."""
        for i, width in enumerate(widths or []):
            ws.set_column(i, i, width)
        if not records:
            ws.write(row, 0, "Is section ke liye kuch nahi mila.", self.sub)
            return row + 2
        columns = list(records[0])
        ws.write_row(row, 0, columns, self.head)
        for record in records:
            row += 1
            for i, name in enumerate(columns):
                self.value(ws, row, i, record[name], percent=name in percent)
        return row + 2


def _height(text: str, width: int) -> int:
    return 16 * max(1, -(-len(str(text)) // width) + str(text).count("\n"))


def _chart_name(text: str) -> str:
    return str(text).lstrip("=")[:80]  # a leading "=" would be read as a cell reference


def _start(w, ws, ds, df, analysis, full, filters):
    ws.set_column(0, 0, 28)
    ws.set_column(1, 1, 92)
    ws.write_string(0, 0, f"{analysis['domain']}: poori report", w.title)
    ws.write(1, 0, f"Banayi gayi {datetime.now():%d %b %Y, %H:%M}", w.sub)
    h = ds.health
    high = sum(f["severity"] == "High" for f in full["findings"])
    facts = [("Rows is report me", f"{len(df):,} of {len(ds.df):,}"),
             ("Filters", filters or "Koi nahi (poora data)"),
             ("Data health", f"{h['score']}% ({h['missing']:,} khali cells, {h['duplicates']:,} duplicate rows mili)"),
             ("Problems mili", f"{len(full['findings'])} (inme {high} turant wali)"),
             ("Sabse pehle ye karein", full["findings"][0]["solution"] if full["findings"] else "Filters badlein"),
             ("Report engine", "AI + calculation" if analysis["source"] == "ai" else "Calculation (AI off)")]
    row = 3
    for name, text in facts:
        ws.write(row, 0, name, w.cell)
        ws.write_string(row, 1, text, w.wrap)
        ws.set_row(row, _height(text, 90))
        row += 1
    row += 1
    ws.write_row(row, 0, ["Sheet", "Isme kya hai"], w.head)
    for name, text in ABOUT.items():
        row += 1
        ws.write_url(row, 0, f"internal:'{name}'!A1", w.cell, name)
        ws.write(row, 1, text, w.wrap)


def _dashboard(w, ws, df, analysis, full):
    ws.set_column(0, 11, 13.5)
    ws.merge_range(0, 0, 0, 11, f"{analysis['domain']} Dashboard",
                   w.fmt(bold=True, font_size=22, font_color="white", bg_color=theme.INK, valign="vcenter", indent=1))
    ws.set_row(0, 40)
    for i, kpi in enumerate(full["kpis"]):
        colour, left = theme.ACCENTS[i % 4], i * 3
        side = {"align": "center", "valign": "vcenter", "bg_color": "#ffffff"}
        ws.merge_range(2, left, 2, left + 2, kpi["label"],
                       w.fmt(**side, font_color=theme.MUTED, bold=True, top=5, top_color=colour))
        ws.merge_range(3, left, 3, left + 2, human(kpi["value"]),
                       w.fmt(**side, font_size=26, bold=True, font_color=colour))
        ws.merge_range(4, left, 4, left + 2, kpi["advice"].split(". ")[0],
                       w.fmt(**side, font_size=9, font_color=theme.MUTED, text_wrap=True))
    ws.set_row(2, 22)
    ws.set_row(3, 40)
    ws.set_row(4, 28)

    # Chart numbers live far to the right so the dashboard stays clean.
    data_col, data_row, placed = 26, 0, 0
    ws.set_column(data_col, data_col + 1, 18)
    for spec in ordered(analysis["charts"]):
        if df.empty:
            break
        table, title = chart_table(df, spec)
        if table.empty:
            continue
        ws.write_row(data_row, data_col, [str(c) for c in table.columns], w.head)
        for r, (key, value) in enumerate(table.itertuples(index=False), start=data_row + 1):
            w.value(ws, r, data_col, key if isinstance(key, pd.Timestamp) else str(key))
            w.value(ws, r, data_col + 1, value)
        first, last = data_row + 1, data_row + len(table)
        kind = {"line": "line", "pie": "doughnut", "bar": "bar"}[spec["type"]]
        chart = w.book.add_chart({"type": kind})
        series = {"categories": ["Dashboard", first, data_col, last, data_col],
                  "values": ["Dashboard", first, data_col + 1, last, data_col + 1],
                  "name": _chart_name(table.columns[1])}
        if kind == "doughnut":
            series["points"] = [{"fill": {"color": c}} for c in (theme.ACCENTS + ["#0ea5e9", "#7c3aed", "#94a3b8"])[:len(table)]]
            series["data_labels"] = {"percentage": True}
            chart.set_hole_size(60)
            chart.set_legend({"position": "bottom"})
        else:
            colour = theme.ACCENTS[placed % 4]
            series.update({"fill": {"color": colour}, "line": {"color": colour, "width": 2.5}, "gap": 60})
            chart.set_legend({"none": True})
            if kind == "bar":
                chart.set_y_axis({"reverse": True})
                chart.set_x_axis({"major_gridlines": {"visible": False}, "num_format": "#,##0"})
            else:
                series["marker"] = {"type": "circle", "size": 6, "fill": {"color": "#ffffff"}, "border": {"color": colour}}
                chart.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True,
                                                                            "line": {"color": "#e4e4f2"}}})
                chart.set_x_axis({"num_format": "mmm-yy"})
        chart.add_series(series)
        chart.set_title({"name": _chart_name(title), "name_font": {"size": 12, "color": theme.INK}})
        chart.set_chartarea({"border": {"color": "#d9d9ec"}})
        chart.set_size({"width": 590, "height": 320})
        ws.insert_chart(6 + (placed // 2) * 17, (placed % 2) * 6, chart, {"x_offset": 4})
        placed += 1
        data_row = last + 2

    row = 6 + ((placed + 1) // 2) * 17
    ws.write(row, 0, "Charts kya keh rahe hain", w.bold)
    for note in full["chart_notes"]:
        row += 1
        ws.merge_range(row, 0, row, 3, note["title"], w.cell)
        ws.merge_range(row, 4, row, 11, note["note"], w.wrap)
        ws.set_row(row, _height(note["note"], 100))
    ws.print_area(0, 0, row, 11)


def _executive(w, ws, analysis, advice):
    ws.set_column(0, 0, 24)
    ws.set_column(1, 1, 105)
    ws.write_string(0, 0, f"{analysis['domain']}: Executive Report", w.title)
    ws.write_row(2, 0, ["Point", "Insight (summary poore data par bana hai)"], w.head)
    row = 2
    for i, point in enumerate(analysis["summary"], start=1):
        row += 1
        ws.write(row, 0, i, w.cell)
        ws.write_string(row, 1, point, w.wrap)
        ws.set_row(row, _height(point, 100))
    if not advice:
        ws.write(row + 2, 0, "AI detail salah ke liye app me free AI key daalein.", w.sub)
        return

    def block(row, heading, items):
        if not items:
            return row
        row += 2
        ws.write_row(row, 0, [heading, "AI ki salah (action se pehle verify karein)"], w.head)
        for name, text in items:
            row += 1
            ws.write_string(row, 0, name, w.wrap)
            ws.write_string(row, 1, text, w.wrap)
            ws.set_row(row, _height(text, 100))
        return row

    row = block(row, "Poori tasveer", [("Overview", advice["overview"])] if advice.get("overview") else [])
    for i, item in enumerate(advice.get("problems", []), start=1):
        steps = "\n".join(f"{n}. {s}" for n, s in enumerate(item["steps"], start=1))
        row = block(row, f"Problem {i}", [("Problem", item["problem"]), ("Wajah ho sakti hai", item["why"]),
                                          ("Solution", item["solution"]), ("Steps", steps)])
    row = block(row, "Mauke", [(str(i), t) for i, t in enumerate(advice.get("opportunities", []), start=1)])
    block(row, "Khatre", [(str(i), t) for i, t in enumerate(advice.get("risks", []), start=1)])


def _problems(w, ws, items):
    for i, width in enumerate([12, 18, 46, 40, 66, 34]):
        ws.set_column(i, i, width)
    ws.write_row(0, 0, ["Kitna zaroori", "Area", "Problem", "Saboot (data se)", "Solution", "Target"], w.head)
    for row, f in enumerate(items, start=1):
        ws.write(row, 0, f["severity"], w.severity[f["severity"]])
        for col, key in enumerate(("area", "problem", "evidence", "solution", "measure"), start=1):
            ws.write_string(row, col, f[key], w.wrap)
        ws.set_row(row, max(_height(f["solution"], 62), _height(f["problem"], 42), _height(f["evidence"], 36)))
    ws.freeze_panes(1, 0)


def _kpis(w, ws, df, analysis, full):
    for i, width in enumerate([34, 18, 18, 52, 70]):
        ws.set_column(i, i, width)
    ws.write_row(0, 0, ["KPI", "Value", "Live Excel formula", "Matlab", "Kya karein"], w.head)
    for row, (spec, kpi) in enumerate(zip(analysis["kpis"], full["kpis"]), start=1):
        ws.write_string(row, 0, kpi["label"], w.wrap)
        w.value(ws, row, 1, kpi["value"])
        formula = _formula(df, spec)
        if formula and kpi["value"] is not None:
            ws.write_formula(row, 2, formula, w.number, kpi["value"])
        else:
            ws.write_blank(row, 2, None, w.cell)
        ws.write_string(row, 3, kpi["meaning"], w.wrap)
        ws.write_string(row, 4, kpi["advice"], w.wrap)
        ws.set_row(row, max(32, _height(kpi["advice"], 66)))
    row = len(full["kpis"]) + 3
    for spec in analysis["charts"]:
        if df.empty:
            break
        table, title = chart_table(df, spec)
        ws.write_string(row, 0, title, w.bold)
        row = w.table(ws, row + 1, table.to_dict("records")) + 1


def _formula(df, spec) -> str | None:
    """A formula over 'Cleaned Data', so the KPI updates when the data is edited."""
    if df.empty:
        return None
    if spec["column"] == "*":
        first = xl_col_to_name(0)
        return f"=ROWS('Cleaned Data'!{first}2:{first}{len(df) + 1})"
    function = {"sum": "SUM", "mean": "AVERAGE", "median": "MEDIAN", "min": "MIN", "max": "MAX",
                "count": "COUNTA"}.get(spec["agg"])
    if not function:
        return None
    letter = xl_col_to_name(df.columns.get_loc(spec["column"]))
    return f"={function}('Cleaned Data'!{letter}2:{letter}{len(df) + 1})"


def _trends(w, ws, full):
    table = full["trend"]
    if table is None or table.empty:
        ws.set_column(0, 0, 60)
        ws.write(0, 0, "Is data me date column nahi hai, isliye trend nahi ban sakta.", w.sub)
        return
    w.table(ws, 0, table.to_dict("records"), [14, 12, 24, 14], percent={"Change %"})
    ws.conditional_format(1, 3, len(table), 3, {"type": "cell", "criteria": "<", "value": 0,
                                                 "format": w.fmt(font_color="#9f1239", bg_color="#ffe4e6")})
    value_col = len(table.columns) - 2
    chart = w.book.add_chart({"type": "column"})
    chart.add_series({"categories": ["Trends", 1, 0, len(table), 0],
                      "values": ["Trends", 1, value_col, len(table), value_col],
                      "name": _chart_name(table.columns[value_col]), "fill": {"color": theme.INDIGO}, "gap": 50})
    chart.set_title({"name": _chart_name(table.columns[value_col]), "name_font": {"size": 12}})
    chart.set_legend({"none": True})
    chart.set_size({"width": 720, "height": 360})
    ws.insert_chart(0, 5, chart)


def _segments(w, ws, segments):
    for i, width in enumerate([28, 12, 18, 16, 12]):
        ws.set_column(i, i, width)
    if not segments:
        ws.write(0, 0, "Category wala koi column nahi mila.", w.sub)
        return
    row = 0
    for name, table in segments:
        ws.write_string(row, 0, f"{name} ke hisaab se", w.bold)
        end = w.table(ws, row + 1, table.to_dict("records"), percent={"Share %"})
        share = table.columns.get_loc("Share %")
        ws.conditional_format(row + 2, share, row + 1 + len(table), share,
                              {"type": "data_bar", "bar_color": "#a5b4fc", "bar_solid": True})
        row = end


def _quality(w, ws, full):
    row = w.table(ws, 0, full["quality"], [26, 52, 10, 70, 14])
    ws.write(row, 0, "Columns ka aapas me rishta", w.bold)
    w.table(ws, row + 1, full["correlations"])


def _data(w, ws, df):
    for c, name in enumerate(df.columns):
        sample = df[name].head(200).dropna().astype(str)
        longest = max([len(name), *sample.str.len().tolist()])
        ws.set_column(c, c, min(max(longest + 3, 11), 45))
        ws.write_string(0, c, name, w.head)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(len(df), 1), len(df.columns) - 1)
