"""Loading, cleaning, profiling, filtering and aggregating tabular data."""
from __future__ import annotations

import csv
import io
import re
import warnings
import zipfile
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MAX_ROWS = 200_000
MAX_COLS = 200
MAX_UNZIPPED = 200 * 1024 * 1024
BLANK = "(Blank)"

NULL_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--", "#n/a", "#value!", "#div/0!", "#ref!"}
# Names that look like identifiers: never summed, even when every value is a number.
ID_NAME = re.compile(r"(^|[\s_\-.])(id|ids|code|no|number|phone|mobile|contact|pin|pincode|zip|sku|imei|gstin|pan|aadhaar)($|[\s_\-.#])", re.I)
YEAR_NAME = re.compile(r"year|saal|fy", re.I)
# Columns where adding up the rows is meaningless, so they are averaged instead.
RATE_NAME = re.compile(r"rate|price|percent|pct|%|age|rating|score|margin|ratio|avg|average", re.I)

DATE_LIKE = re.compile(
    r"^\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{1,2}[\s\-](jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-,]*\d{2,4}"
    r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-]\d{1,2},?[\s\-]\d{2,4})"
    r"([ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?(\s*[ap]m)?(Z|[+\-]\d{2}:?\d{2})?)?\s*$",
    re.I,
)


@dataclass
class Dataset:
    df: pd.DataFrame
    kinds: dict[str, str]  # column -> numeric | categorical | date | text
    health: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def of_kind(self, kind: str) -> list[str]:
        return [c for c, k in self.kinds.items() if k == kind]


# ---------------------------------------------------------------- loading

def check_xlsx(content: bytes) -> None:
    """A small .xlsx can unpack into gigabytes and take the shared server down."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
            raise ValueError("Excel file andar se bahut badi hai. Chhoti file ya CSV upload karein.")


def excel_sheets(content: bytes) -> list[str]:
    check_xlsx(content)
    with pd.ExcelFile(io.BytesIO(content), engine="openpyxl") as book:
        return list(book.sheet_names)


def read_file(content: bytes, filename: str, sheet: str | None = None) -> pd.DataFrame:
    """Read raw cells. CSV values stay text so that codes like 00123 survive."""
    name = filename.lower()
    if name.endswith(".xlsx"):
        check_xlsx(content)
        return pd.read_excel(io.BytesIO(content), sheet_name=sheet or 0, engine="openpyxl", nrows=MAX_ROWS + 1)
    if not name.endswith(".csv"):
        raise ValueError("Sirf .xlsx ya .csv file upload karein.")
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        sep = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    return pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False,
                       nrows=MAX_ROWS + 1, on_bad_lines="skip")


# ---------------------------------------------------------------- cleaning

def _unique_names(names) -> list[str]:
    seen: set[str] = set()
    out = []
    for i, raw in enumerate(names):
        base = " ".join(str(raw).split()) or f"Column {i + 1}"
        if base.lower().startswith("unnamed:"):
            base = f"Column {i + 1}"
        name, n = base[:80], 2
        while name in seen:
            name, n = f"{base[:76]} ({n})", n + 1
        seen.add(name)
        out.append(name)
    return out


def _clean_cell(value):
    if isinstance(value, str):
        value = value.strip()
        return np.nan if value.lower() in NULL_TOKENS else value
    return value


def _to_number(s: pd.Series) -> pd.Series:
    text = s.astype(str).str.strip()
    text = text.str.replace(r"^\((.*)\)$", r"-\1", regex=True)  # (500) means -500
    text = text.str.replace(r"(₹|\$|€|£|\bRs\.?|\bINR\b|,|\s|%|/-)", "", regex=True, flags=re.I)
    return pd.to_numeric(text, errors="coerce").where(s.notna())


def _parse_dates(s: pd.Series) -> tuple[pd.Series, str]:
    text = s.dropna().astype(str)
    parts = text.str.extract(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}").dropna().astype(int)
    note = ""
    dayfirst = True
    if len(parts):
        if (parts[0] > 12).any():
            dayfirst = True
        elif (parts[1] > 12).any():
            dayfirst = False
        else:
            note = "dates ambiguous thi, DD/MM/YYYY maana gaya"
    iso = text.str.match(r"^\s*\d{4}").mean() > 0.5
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(s.astype("string"), errors="coerce", format="mixed",
                                dayfirst=False if iso else dayfirst, utc=True)
    return parsed.dt.tz_localize(None), note


def clean(raw: pd.DataFrame, drop_duplicates: bool = False) -> Dataset:
    notes: list[str] = []
    if len(raw) > MAX_ROWS:
        raw = raw.iloc[:MAX_ROWS]
        notes.append(f"File badi thi: sirf pehli {MAX_ROWS:,} rows li gayi.")
    if raw.shape[1] > MAX_COLS:
        raw = raw.iloc[:, :MAX_COLS]
        notes.append(f"Sirf pehle {MAX_COLS} columns liye gaye.")

    df = raw.copy()
    df.columns = _unique_names(df.columns)
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(_clean_cell)

    empty_cols = [c for c in df.columns if df[c].isna().all()]
    df = df.drop(columns=empty_cols)
    before = len(df)
    df = df.dropna(how="all").reset_index(drop=True)
    empty_rows = before - len(df)
    if empty_cols:
        notes.append(f"{len(empty_cols)} khali column hataye gaye.")
    if empty_rows:
        notes.append(f"{empty_rows} khali rows hatayi gayi.")
    if df.empty or not len(df.columns):
        raise ValueError("File me koi data nahi mila.")

    kinds: dict[str, str] = {}
    invalid_cells = 0
    for col in df.columns:
        s = df[col]
        present = int(s.notna().sum())
        if pd.api.types.is_datetime64_any_dtype(s):
            kinds[col] = "date"
            if getattr(s.dt, "tz", None) is not None:
                df[col] = s.dt.tz_localize(None)
            continue
        if pd.api.types.is_bool_dtype(s):
            df[col] = s.map({True: "Yes", False: "No"})
            kinds[col] = "categorical"
            continue

        text = s.dropna().astype(str)
        if s.dtype == object and text.head(500).str.match(DATE_LIKE).mean() >= 0.9:
            parsed, note = _parse_dates(s)
            if parsed.notna().sum() >= 0.9 * present:
                bad = present - int(parsed.notna().sum())
                invalid_cells += bad
                df[col] = parsed
                kinds[col] = "date"
                notes.append(f"'{col}' ko date banaya" + (f" ({note})" if note else "")
                             + (f", {bad} galat values khali ki" if bad else "") + ".")
                continue

        leading_zero = text.str.match(r"^0\d+$").any()
        if not leading_zero and not ID_NAME.search(col):
            numbers = _to_number(s)
            if present and numbers.notna().sum() >= 0.9 * present:
                numbers = numbers.replace([np.inf, -np.inf], np.nan)
                bad = present - int(numbers.notna().sum())
                invalid_cells += bad
                df[col] = numbers
                whole = numbers.dropna()
                if YEAR_NAME.search(col) and len(whole) and whole.between(1900, 2100).all() and (whole % 1 == 0).all():
                    df[col] = numbers.astype("Int64").astype("string").astype(object).where(numbers.notna(), np.nan)
                    kinds[col] = "categorical"
                else:
                    kinds[col] = "numeric"
                    if s.dtype == object:
                        notes.append(f"'{col}' ko number banaya" + (f" ({bad} galat values khali ki)" if bad else "") + ".")
                continue

        # Everything else is text; mixed types are unified to str.
        df[col] = s.map(lambda v: v if pd.isna(v) else str(v)).astype(object)
        unique = df[col].nunique()
        is_id = bool(ID_NAME.search(col)) and unique > 0.9 * max(present, 1)
        kinds[col] = "categorical" if not is_id and unique <= min(1000, max(50, 0.5 * len(df))) else "text"

    duplicates = int(df.duplicated().sum())
    rows_before, cols = len(df), len(df.columns)
    missing = int(df.isna().sum().sum())
    cells = rows_before * cols
    missing_pct = 100 * missing / cells
    duplicate_pct = 100 * duplicates / rows_before
    score = 100 * (1 - missing / cells) * (1 - duplicates / rows_before)
    if drop_duplicates and duplicates:
        df = df.drop_duplicates().reset_index(drop=True)
        notes.append(f"{duplicates} duplicate rows hatayi gayi.")

    health = {
        "rows": len(df), "columns": cols, "missing": missing, "missing_pct": round(missing_pct, 2),
        "duplicates": duplicates, "duplicate_pct": round(duplicate_pct, 2), "empty_rows": empty_rows,
        "empty_cols": len(empty_cols), "invalid": invalid_cells, "score": round(score, 1),
    }
    return Dataset(df=df, kinds=kinds, health=health, notes=notes)


# ---------------------------------------------------------------- profile sent to the AI

def _short(value, limit: int = 40):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return round(float(value), 2)
    return str(value)[:limit]


def profile(ds: Dataset, max_cols: int = 30) -> dict:
    """Compact schema, summary stats and 5 sample rows. This is all the AI ever sees."""
    cols = list(ds.df.columns)[:max_cols]
    columns = []
    for col in cols:
        s, kind = ds.df[col], ds.kinds[col]
        info: dict = {"name": col, "type": kind, "missing": int(s.isna().sum())}
        if s.notna().any():
            if kind == "numeric":
                info.update({k: _short(getattr(s, k)()) for k in ("sum", "mean", "median", "min", "max")})
            elif kind == "date":
                info.update(min=_short(s.min()), max=_short(s.max()))
            else:
                info["unique"] = int(s.nunique())
                if kind == "categorical":
                    info["top"] = {str(k)[:30]: int(v) for k, v in s.value_counts().head(5).items()}
        columns.append(info)
    sample = [{c: _short(v) for c, v in row.items()} for row in ds.df[cols].head(5).to_dict("records")]
    return {"rows": len(ds.df), "columns": columns, "sample_rows": sample}


# ---------------------------------------------------------------- filtering and aggregation

def apply_filters(ds: Dataset, categories: dict[str, list], dates: dict[str, tuple]) -> pd.DataFrame:
    df = ds.df
    mask = pd.Series(True, index=df.index)
    for col, chosen in categories.items():
        if chosen:
            mask &= df[col].fillna(BLANK).isin(chosen)
    for col, (start, end) in dates.items():
        mask &= df[col].between(pd.Timestamp(start), pd.Timestamp(end) + pd.Timedelta(days=1), inclusive="left")
    return df[mask]


def aggregate(df: pd.DataFrame, column: str, agg: str):
    if column == "*" or agg == "count":
        return len(df) if column == "*" else int(df[column].count())
    if agg == "nunique":
        return int(df[column].nunique())
    s = df[column].dropna()
    if s.empty:
        return None
    return float(getattr(s, agg)())


def date_freq(s: pd.Series) -> str:
    span = (s.max() - s.min()).days if s.notna().any() else 0
    return "D" if span <= 45 else "W" if span <= 180 else "M" if span <= 1100 else "Y"


def group(df: pd.DataFrame, by: str, column: str, agg: str, freq: str | None = None) -> pd.DataFrame:
    """Group into a two-column frame: [by, value label]."""
    label = "Count" if column == "*" else f"{agg.title()} of {column}"
    if label == by:
        label = f"{label} (value)"
    if freq:
        keys = df[by].dt.to_period(freq).dt.start_time
    else:
        keys = df[by].fillna(BLANK)
    if column == "*":
        out = df.groupby(keys, sort=True).size()
    else:
        how = agg if agg != "sum" else lambda x: x.sum(min_count=1)
        out = df[column].groupby(keys, sort=True).agg(how)
    out = out.dropna()
    out.index.name = by
    return out.rename(label).reset_index()


def period_change(df: pd.DataFrame, date_col: str, column: str, agg: str) -> tuple[float, str] | None:
    """% change of the latest month against the same days of the month before."""
    dated = df[df[date_col].notna()]
    if dated.empty:
        return None
    end = dated[date_col].max().normalize()
    start = end.replace(day=1)
    prev_start = start - pd.offsets.MonthBegin(1)
    whole = end.is_month_end
    prev_end = start if whole else min(prev_start + pd.Timedelta(days=end.day), start)
    # A month that the data only partly covers would give a false rise or fall.
    if dated[date_col].min() > prev_start + pd.Timedelta(days=6):
        return None
    now = aggregate(dated[dated[date_col] >= start], column, agg)
    before = aggregate(dated[(dated[date_col] >= prev_start) & (dated[date_col] < prev_end)], column, agg)
    if not before or now is None:
        return None
    label = f"{end:%b %Y} vs {prev_start:%b}" + ("" if whole else f" (1–{end.day} tareekh)")
    return 100 * (now - before) / abs(before), label


def human(value) -> str:
    """Compact Indian-style number: 1.25 Cr, 3.4 L, 12.5 K."""
    if value is None or pd.isna(value):
        return "—"
    v = float(value)
    for limit, suffix in ((1e7, " Cr"), (1e5, " L"), (1e3, " K")):
        if abs(v) >= limit:
            return f"{v / limit:,.2f}{suffix}"
    return f"{v:,.0f}" if v == int(v) else f"{v:,.2f}"
