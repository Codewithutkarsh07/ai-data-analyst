"""AI Data Analyst: Streamlit UI. Run with:  python -m streamlit run app.py"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import date

import pandas as pd
import streamlit as st

from core import agent, ai, data, report, theme
from core.excel import build_workbook
from core.charts import figure, ordered
from core.export import dashboard_cards, to_html
from core.samples import SAMPLES

st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")


def setting(name: str, default: str = "") -> str:
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:  # no secrets.toml at all
        pass
    return os.environ.get(name, default)


# Protects a shared key on a public deployment. Visitors using their own key are not limited.
CALL_LIMIT = int(setting("AI_CALLS_PER_SESSION", "20"))
DAILY_LIMIT = int(setting("AI_CALLS_PER_DAY", "200"))


def md(text) -> str:
    """Escape Markdown so data or AI text cannot inject links or images."""
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~$:])", r"\\\1", str(text))


@st.cache_resource
def shared_usage() -> dict:
    """One counter for all visitors, so a public link cannot drain the owner's free key."""
    return {"day": date.today(), "calls": 0, "lock": threading.Lock()}


def spend_call(providers: list[dict]) -> None:
    """Count calls that use the owner's shared keys. A visitor's own key is not limited."""
    if all(p["own"] for p in providers):
        return
    used = st.session_state.get("ai_calls", 0)
    if used >= CALL_LIMIT:
        raise ai.AIError(f"Aapki AI limit ({CALL_LIMIT}) poori ho gayi. Sidebar me apni free key daalein.")
    usage = shared_usage()
    with usage["lock"]:
        if usage["day"] != date.today():
            usage.update(day=date.today(), calls=0)
        if usage["calls"] >= DAILY_LIMIT:
            raise ai.AIError("Aaj ki free AI limit khatam ho gayi. Sidebar me apni free key daalein.")
        usage["calls"] += 1
    st.session_state["ai_calls"] = used + 1


@st.cache_data(max_entries=3, ttl=600, show_spinner=False)
def load_upload(content: bytes, name: str, sheet: str | None, dedupe: bool) -> data.Dataset:
    return data.clean(data.read_file(content, name, sheet), dedupe)


@st.cache_data(show_spinner=False)
def load_sample(name: str, dedupe: bool) -> data.Dataset:
    return data.clean(SAMPLES[name](), dedupe)


def pick_sample(name: str) -> None:
    st.session_state["sample"] = name
    st.session_state["uploader_id"] = st.session_state.get("uploader_id", 0) + 1  # clears the uploader


# ---------------------------------------------------------------- 1. onboarding

st.html(f"<style>@import url('{theme.FONT_URL}');{theme.CSS}"
        ".block-container{max-width:1240px;padding-top:3.5rem}"
        "[data-testid='stTabs'] button[role='tab'] p{font-size:15.5px;font-weight:700}"
        "[class*='st-key-chartcard']{background:#fff}"
        "</style>")
st.html(theme.hero("AI Data Analyst", "Excel ya CSV daaliye. KPI, charts, Hinglish report aur download turant taiyaar.",
                   ["Data cleaning", "AI insights", "Chat with data", "Excel aur HTML export"]))

with st.container(border=True):
    left, right = st.columns([3, 2], gap="large")
    with left:
        upload = st.file_uploader("Apni file upload karein", type=["xlsx", "csv"],
                                  key=f"upload_{st.session_state.get('uploader_id', 0)}")
    with right:
        st.write("Ya demo data se try karein:")
        st.button("🚀 Load Sample Sales Data", type="primary", on_click=pick_sample, args=("Sales",), width="stretch")
        a, b = st.columns(2)
        a.button("📦 Inventory", on_click=pick_sample, args=("Inventory",), width="stretch")
        b.button("👥 HR", on_click=pick_sample, args=("HR",), width="stretch")
    st.caption("File disk par save nahi hoti. AI chalu karne par data ka summary aur 5 sample rows AI service "
               "ko jaate hain. Aadhaar, PAN, bank ya customer ki niji jaankari wali file upload na karein. "
               "Sirf wahi data daalein jiska aapko adhikar hai; results jaanch kar hi faisla lein.")


with st.sidebar:
    st.header("⚙️ Settings")
    providers = []
    with st.expander("Free AI keys"):
        st.caption("Koi ek kaafi hai. Ek fail ho to agla chalta hai. Key sirf is session me rehti hai.")
        for name, info in ai.PROVIDERS.items():
            typed = st.text_input(f"{name} key", type="password")
            key = typed or setting(info["key"])
            if key:
                providers.append({"name": name, "key": key, "own": bool(typed),
                                  "model": setting(info["model_setting"], info["model"])})
            st.markdown(f"[{name} ki free key banayein]({info['signup']})")
        st.caption("Dhyan: Gemini aur OpenRouter ke free plan me bheja gaya data model training me use ho sakta hai.")
    # A visitor's own key replaces the shared ones, so their questions never use the owner's quota.
    providers = [p for p in providers if p["own"]] or providers
    # With the owner's key, a visitor has to switch AI on before anything leaves the app.
    use_ai = st.toggle("AI analysis use karein", value=any(p["own"] for p in providers), disabled=not providers,
                       help="AI ko column names, types, summary stats, 5 sample rows aur calculate kiye hue totals "
                            "(jaise city-wise sales) jaate hain. Sensitive data ho to band rakhein.")
    dedupe = st.checkbox("Duplicate rows hata dein", value=False)

# ---------------------------------------------------------------- 2. load and clean

try:
    if upload is not None:
        st.session_state.pop("sample", None)
        content = upload.getvalue()
        sheet = None
        if upload.name.lower().endswith(".xlsx"):
            sheets = data.excel_sheets(content)
            if len(sheets) > 1:
                sheet = st.selectbox("Excel sheet chunein", sheets)
        with st.spinner("Data clean ho raha hai..."):
            ds = load_upload(content, upload.name, sheet, dedupe)
        source_id = hashlib.sha256(content + f"|{sheet}|{dedupe}".encode()).hexdigest()[:16]
        source_name = upload.name
    elif "sample" in st.session_state:
        source_name = f"Sample {st.session_state['sample']} data"
        ds = load_sample(st.session_state["sample"], dedupe)
        source_id = f"sample-{st.session_state['sample']}-{dedupe}"
    else:
        st.info("Shuru karne ke liye file upload karein ya **Load Sample Sales Data** dabayein.")
        st.stop()
except ValueError as exc:
    st.error(str(exc) if "data nahi" in str(exc) or "upload" in str(exc) else "File padh nahi paye. Format check karein.")
    st.stop()
except Exception:
    st.error("File padh nahi paye. Check karein ki file corrupt ya password-protected to nahi hai.")
    st.stop()

# ---------------------------------------------------------------- health panel

h = ds.health
st.html(theme.health_strip(h))
if dedupe and h["duplicates"]:
    st.caption(f"{h['duplicates']:,} duplicate rows hata di gayi hain.")


with st.expander("Columns, cleaning log aur data preview"):
    for label, kind in (("Numeric", "numeric"), ("Categorical", "categorical"), ("Date", "date"), ("Text / ID", "text")):
        if ds.of_kind(kind):
            st.markdown(f"**{label}:** {md(', '.join(ds.of_kind(kind)))}")
    for note in ds.notes:
        st.markdown(f"- {md(note)}")
    st.dataframe(ds.df.head(100), width="stretch", hide_index=True)

# ---------------------------------------------------------------- 3. analysis (once per dataset)

prof = data.profile(ds)
use_ai = use_ai and bool(providers)
used = ",".join(f"{p['name']}:{p['model']}" for p in providers)
cache_key = f"{source_id}|{'ai' if use_ai else 'rules'}|{used}"
analyses = st.session_state.setdefault("analyses", {})
if cache_key not in analyses:
    if use_ai:
        try:
            spend_call(providers)
            with st.spinner("AI analyst data samajh raha hai..."):
                analyses[cache_key] = ai.analyze(ds, prof, providers)
        except ai.AIError as exc:
            analyses[cache_key] = {**ai.rule_based(ds), "error": str(exc)}
    else:
        analyses[cache_key] = ai.rule_based(ds)
analysis = analyses[cache_key]

if analysis.get("error"):
    st.warning(f"{analysis['error']} Abhi rule-based report dikha rahe hain.")
    if st.button("🔁 AI dobara try karein"):
        del analyses[cache_key]
        st.rerun()
elif analysis["source"] == "rules":
    st.info("AI band hai, isliye rule-based report dikh rahi hai. AI report ke liye sidebar me koi free AI key daalein.")

with st.sidebar:
    with st.expander("AI ko kya bheja jaata hai?"):
        st.code(json.dumps(json.loads(ai.build_payload(prof)), indent=1, ensure_ascii=False), language="json")

# ---------------------------------------------------------------- 4. filters

categories: dict[str, list] = {}
dates: dict[str, tuple] = {}
with st.sidebar:
    st.header("🔎 Filters")
    for col in ds.of_kind("date")[:3]:
        series = ds.df[col].dropna()
        if series.empty:
            continue
        lo, hi = series.min().date(), series.max().date()
        picked = st.date_input(col, (lo, hi), min_value=lo, max_value=hi, key=f"{source_id}_date_{col}")
        if isinstance(picked, (tuple, list)) and len(picked) == 2 and tuple(picked) != (lo, hi):
            dates[col] = tuple(picked)
    for col in ds.of_kind("categorical")[:10]:
        options = ds.df[col].fillna(data.BLANK)
        if 1 < options.nunique() <= 300:
            chosen = st.multiselect(col, sorted(options.unique(), key=str), key=f"{source_id}_cat_{col}",
                                    placeholder="Sab")
            if chosen:
                categories[col] = chosen

df = data.apply_filters(ds, categories, dates)
filter_text = "; ".join(
    [f"{col}: {', '.join(map(str, v))}" for col, v in categories.items()]
    + [f"{col}: {a:%d %b %Y} to {b:%d %b %Y}" for col, (a, b) in dates.items()])

st.header(f"{md(analysis['domain'])} Dashboard", divider=False)
st.caption(f"{md(source_name)}: {len(df):,} of {len(ds.df):,} rows")


if df.empty:
    st.warning("Is filter combination me koi data nahi hai. Filters badlein.")
    st.stop()

# ---------------------------------------------------------------- KPIs

date_col = next(iter(ds.of_kind("date")), None)
st.html(theme.kpi_cards(dashboard_cards(df, ds.df, analysis["kpis"], date_col, bool(filter_text))))

# ---------------------------------------------------------------- detailed report

full = report.build(ds, df, analysis)
advice = None
if use_ai and analysis["source"] == "ai":
    advices = st.session_state.setdefault("advice", {})
    advice_key = f"{cache_key}|{filter_text}"
    if advice_key not in advices:
        try:
            spend_call(providers)
            with st.spinner("AI har problem ka solution soch raha hai..."):
                advices[advice_key] = ai.advise(analysis, full, providers)
        except ai.AIError as exc:
            advices[advice_key] = {"error": str(exc)}
    advice = advices[advice_key]
    if "error" in advice:
        st.warning(f"AI detail salah nahi ban payi: {advice['error']}")
        advice = None

stem = re.sub(r"[^A-Za-z0-9]+", "_", source_name.rsplit(".", 1)[0]).strip("_") or "report"
excel_args = (ds, df, analysis, filter_text, advice)
urgent = sum(f["severity"] == "High" for f in full["findings"])
# The files are built only when a button is clicked.
st.download_button(
    f"📥 Poori Excel report download karein ({len(full['findings'])} problems, {urgent} turant wali)",
    data=lambda: build_workbook(*excel_args), file_name=f"{stem}_full_report.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary", width="stretch", on_click="ignore")

# ---------------------------------------------------------------- report, charts, chat

report_tab, problem_tab, charts_tab, chat_tab, export_tab = st.tabs(
    ["📝 Executive Summary", "🛠️ Problems aur Solutions", "📈 Charts", "🤖 AI Agent", "⬇️ Download"])

with report_tab:
    st.html(theme.insights(analysis["summary"]))
    st.caption("Yeh summary poore data par bani hai; KPI aur charts filters ke saath badalte hain. "
               "AI ke points ko action lene se pehle verify karein.")

with problem_tab:
    if advice:
        st.subheader("AI ki poori salah")
        st.markdown(md(advice["overview"]))
        for item in advice["problems"]:
            with st.expander(md(item["problem"])):
                st.markdown(f"**Wajah:** {md(item['why'])}")
                st.markdown(f"**Solution:** {md(item['solution'])}")
                for n, step in enumerate(item["steps"], 1):
                    st.markdown(f"{n}\\. {md(step)}")
    st.subheader("Data se mili problems")
    st.html(theme.issues(full["findings"]))
    st.subheader("Har KPI ka matlab")
    for k in full["kpis"]:
        st.markdown(f"**{md(k['label'])}: {md(data.human(k['value']))}.** {md(k['meaning'])} {md(k['advice'])}")

with charts_tab:
    if not analysis["charts"]:
        st.info("Is data me chart banane layak category ya date column nahi mila.")
    bottom = False
    if any(s["type"] == "bar" for s in analysis["charts"]):
        bottom = st.segmented_control("Bar charts me dikhayein", ["Top", "Bottom"], default="Top") == "Bottom"
    specs = ordered(analysis["charts"])
    wide = [s for s in specs if s["type"] == "line"]
    rest = [s for s in specs if s["type"] != "line"]
    slots = [st.container(border=True, key=f"chartcard_wide_{n}") for n in range(len(wide))]
    for start in range(0, len(rest), 2):
        pair = st.columns(2) if len(rest) - start > 1 else [st]
        slots += [column.container(border=True, key=f"chartcard_{start}_{n}") for n, column in enumerate(pair)]
    for i, (slot, spec) in enumerate(zip(slots, wide + rest)):
        fig = figure(df, spec, bottom)
        if fig is None:
            slot.info(f"{md(spec['title'])}: is filter me data nahi hai.")
        else:
            slot.plotly_chart(fig, width="stretch", key=f"chart_{i}", theme=None,
                              config={"displaylogo": False})


with chat_tab:
    st.markdown("**AI Agent** aapke sawal ki khud kai step me jaanch karta hai aur har step dikhata hai.")
    if not use_ai:
        st.info("Agent chalane ke liye free AI key chahiye: sidebar me **Free AI keys** kholein, "
                "key daalein aur **AI analysis** chalu karein.")
        for name, info in ai.PROVIDERS.items():
            st.markdown(f"- [{name} ki free key banayein]({info['signup']})")
    else:
        st.caption("Calculation yahin hoti hai. AI ko column stats aur har step ke totals jaate hain, poori rows nahi.")
        history = st.session_state.setdefault("chat", {}).setdefault(source_id, [])
        examples = ["Sabse badi problem kya hai aur kyun?", "Pichhle mahine me kya badla aur kyun?",
                    "Kis segment par dhyan dena chahiye?"]
        picked = None
        for column, example in zip(st.columns(len(examples)), examples):
            if column.button(example, width="stretch"):
                picked = example
        with st.form("chat_form", clear_on_submit=True):
            question = st.text_input("Apna sawal likhein", max_chars=500,
                                     placeholder="Jaise: Sales kyun giri?")
            if st.form_submit_button("Jaanch shuru karein", type="primary"):
                picked = question.strip() or picked
        if picked:
            with st.status("Agent jaanch kar raha hai...", expanded=True) as status:
                outcome = agent.run(ds, df, picked, providers, filter_text,
                                    spend=lambda: spend_call(providers), on_step=lambda why: st.write(md(why)))
                status.update(label=f"Jaanch poori: {len(outcome['steps'])} step", state="complete", expanded=False)
            history.append((picked, outcome))
        for question, outcome in reversed(history[-5:]):
            with st.chat_message("user"):
                st.markdown(md(question))
            with st.chat_message("assistant"):
                st.markdown(md(outcome["answer"]))
                if outcome["steps"]:
                    with st.expander(f"Saboot: {len(outcome['steps'])} jaanch"):
                        for n, step in enumerate(outcome["steps"], 1):
                            st.markdown(f"**{n}. {md(step['why'])}**")
                            if step["table"] is None:
                                st.markdown(md(step["text"]))
                            else:
                                st.dataframe(step["table"], hide_index=True)

with export_tab:
    st.write("Downloads me abhi ke filters wala data jaata hai. Excel report upar wale bade button se milegi.")
    st.markdown("**Excel me ye sheets hoti hain:** Start Here, Dashboard, AI Executive Report, Problems & Solutions, "
                "Action Plan, KPI & Group Summary, Trends, Segment Analysis, Data Quality, Column Guide, Cleaned Data.")
    html_args = (df, ds.df, analysis, ds.health, filter_text, date_col, full["findings"])
    st.download_button("🌐 Download Interactive HTML Dashboard (.html)", data=lambda: to_html(*html_args),
                       file_name=f"{stem}_dashboard.html", mime="text/html", width="stretch", on_click="ignore")
