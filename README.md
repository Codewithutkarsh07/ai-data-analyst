# AI Data Analyst

Excel/CSV upload karein → data cleaning → AI KPIs, charts aur Hinglish summary → filters, chat → Excel / HTML download.

## Apne computer par chalayein

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Browser me `http://localhost:8501` khulega. Bina key ke bhi app chalta hai (rule-based report).

## Free AI keys (koi ek kaafi)

| Service | Key kahan se | Default model |
|---|---|---|
| Groq | https://console.groq.com/keys | `openai/gpt-oss-120b` |
| Google Gemini | https://aistudio.google.com/apikey | `gemini-3.5-flash-lite` |
| OpenRouter | https://openrouter.ai/settings/keys | `openrouter/free` |

App ke sidebar me key daalein, ya `.streamlit/secrets.toml.example` ko `secrets.toml` banakar usme likhein.
Ek service fail ho to agli apne aap chalti hai. Gemini aur OpenRouter ke free plan me data training me use ho sakta hai.
Model badalne ke liye `GROQ_MODEL`, `GEMINI_MODEL` ya `OPENROUTER_MODEL` set karein.

## AI Agent

"AI Agent" tab me sawal poochein (jaise "Sales kyun giri?"). Agent zyada se zyada 4 jaanch karta hai, har nateeja
padhkar agla step tay karta hai, aur saboot ke saath jawab deta hai. Usko poori rows ya naam/ID wale column nahi jaate.
Ek sawal me 5 tak AI calls lagti hain.

## Excel report ki sheets

Start Here, Dashboard, AI Executive Report, Problems & Solutions, Action Plan, KPI & Group Summary (live formulas),
Trends, Segment Analysis, Data Quality, Column Guide, Cleaned Data.

## Public link (Streamlit Community Cloud)

1. Project ko GitHub repo me push karein (`secrets.toml` `.gitignore` me hai).
2. [share.streamlit.io](https://share.streamlit.io) → New app → repo aur `app.py` chunein.
3. App settings → **Secrets** me `GROQ_API_KEY = "..."` daalein.

## Limits aur privacy

- AI ko column names, types, summary stats, 5 sample rows aur calculate kiye hue totals (jaise city-wise sales) jaate hain.
  **Sample rows me asli naam/phone ho sakte hain**, isliye sensitive data par AI toggle band rakhein.
- AI ke bina bhi problems, solutions aur poori Excel report banti hai.
- Public link par aapki shared key `AI_CALLS_PER_SESSION` (20) aur `AI_CALLS_PER_DAY` (200, sab visitors milakar)
  se bachti hai. Visitor apni key daale to sirf uski key use hoti hai. Server restart par din ki ginti reset hoti hai.
- Upload 25 MB, 200,000 rows aur 200 columns tak. Excel file ki ek baar me ek sheet analyse hoti hai.

## Test

```powershell
python -m unittest discover -s tests -v
```
