# AI-Powered CFO Finance Control Tower

**AICA Level 2 — Individual Capstone Project**

An AI-assisted finance control tower for Chartered Accountants, CFOs, Financial Controllers
and Finance Managers — combining Python-based financial analytics with Google Gemini for
natural-language commentary, across four integrated modules:

1. **AI Journal Entry Auditor** — flags unusual/erroneous General Ledger entries
2. **AI MIS & Variance Analyst** — automates management reporting and variance analysis
3. **Cash Flow & Working Capital Intelligence** — 13-week cash forecasting and ageing analysis
4. **AI CFO Executive Assistant** — conversational Q&A grounded in the outputs of modules 1-3

![Architecture](docs/architecture.png)

> All data shown in this application (ABC Industries Private Limited) is **synthetically
> generated** for demonstration purposes only. It does not represent any real company.

---

## Quick start

```bash
# 1. Create and activate a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure your Gemini API key
cp .env.example .env
# edit .env and set GEMINI_API_KEY (get a free key at https://aistudio.google.com/app/apikey)

# 4. (Optional, only if you have no synthetic sample data yet / want to regenerate it)
python3 core/synthetic_data.py

# 5. Run the app
streamlit run app.py
```

The app opens at `http://localhost:8501`. Each module page lets you upload your own
Excel/CSV, or click **"Use sample data"** to load the bundled synthetic dataset instantly.

**The app runs fully even without a Gemini API key** — AI commentary gracefully falls back to
a clearly-labelled offline summary built from the same computed figures, so the Python
analytics are always usable.

---

## Why `google-genai` and not `google-generativeai`

This project uses Google's **current, actively maintained** Gemini SDK
(`from google import genai`). The older `google-generativeai` package (sometimes seen in
older tutorials) was deprecated and is no longer actively maintained — using it today would
mean submitting a capstone built on a library Google itself is phasing out. `requirements.txt`
and `core/ai_commentary.py` reflect the current recommendation as of this submission.

---

## Project structure

```
ai-cfo-control-tower/
├── app.py                          # Home dashboard (Streamlit entry point)
├── pages/
│   ├── 1_Journal_Entry_Auditor.py
│   ├── 2_MIS_Variance_Analyst.py
│   ├── 3_Cashflow_Working_Capital.py
│   └── 4_CFO_Executive_Assistant.py
├── ui_common.py                    # Shared Streamlit display helpers (theme, KPI cards, upload widget)
├── core/                           # Pure Python/pandas — zero Streamlit dependency, independently testable
│   ├── synthetic_data.py           # ABC Industries synthetic dataset generator
│   ├── journal_auditor.py          # Module 1 logic
│   ├── mis_variance.py             # Module 2 logic
│   ├── cashflow.py                 # Module 3 logic
│   ├── ai_commentary.py            # Gemini wrapper (Modules 1-4), with offline fallback
│   └── db.py                       # Local SQLite persistence (+ optional Supabase)
├── data/sample/                    # Pre-generated synthetic Excel files (8 files)
├── tests/
│   └── test_core.py                # 17 automated tests — pytest tests/test_core.py -v
├── docs/
│   ├── architecture.png
│   └── make_architecture_diagram.py
├── .streamlit/config.toml          # Navy/white/gold theme
├── requirements.txt
└── .env.example
```

---

## Running tests

```bash
pytest tests/test_core.py -v
```

17 tests cover: General Ledger balancing, exception-detection recall/precision against a
planted answer key, variance/ratio arithmetic, cash flow shortfall detection, input
validation (missing/invalid columns), and that the AI layer never raises regardless of
whether Gemini is configured.

---

## How each module was actually validated

Being upfront about what was tested and how, since "Gemini says something sensible" isn't
independently checkable without a live key:

- **Module 1 (Journal Auditor):** The synthetic GL has 35 *deliberately planted* anomalies
  (duplicates, round-figure postings, weekend postings, month-end provisions, unusual
  debit/credit reversals) with an internal, never-shipped answer key
  (`tests/_fixtures_answer_key.json`). The detector catches **33/35 (94%)** at a flag rate of
  **~8% of all entries** (82 flagged out of 1,030) — a usable signal-to-noise ratio, not a
  list that dumps a third of the ledger on the reviewer. The two misses are an honest,
  explainable limitation: the direction-anomaly detector learns each ledger's "normal" side
  from the period's own data (so it works on *any* uploaded GL, not just ours); a planted
  reversal that's large relative to a low-volume ledger can itself dilute the statistic it's
  being measured against. This was a deliberate design choice over hard-coding ledger names,
  which would not generalise to a real uploaded GL.
- **Module 2 (MIS & Variance):** Verified against hand-computed expected values (e.g. a
  cost line increasing is classified "Adverse", a revenue line increasing is "Favourable";
  ratio math checked against a toy P&L with known margins).
- **Module 3 (Cash Flow):** The synthetic ageing data intentionally models a common BPO
  risk — two large government clients (slow-paying, ~77-day DSO) driving customer
  concentration — and the 13-week forecast has a deliberately planted liquidity dip. Both are
  confirmed detected by the module's own logic, not just eyeballed.
- **Module 4 (CFO Assistant):** Grounding logic tested by feeding it a context bundle built
  from the actual session results of Modules 1-3 and confirming the offline fallback (no
  Gemini key) still surfaces the real underlying figures rather than a generic non-answer.
- **Streamlit pages:** `streamlit` cannot be installed in the sandbox this was built in (no
  outbound network access), so every page was syntax-checked (`py_compile`) and then
  exercised end-to-end against a purpose-built minimal Streamlit stub
  (`core`/UI logic unchanged, only `streamlit`'s widget calls were faked) covering both the
  idle state and the full upload → analyze → AI-commentary → download flow for all four
  pages plus the home dashboard. **You should still do one real `streamlit run app.py` smoke
  test yourself before recording the demo** — this is the one layer that could not be
  verified against the real library here.

---

## Known limitations

- Gemini responses themselves were not verified live (no network/API access in the build
  environment) — the prompt construction and offline-fallback paths were tested instead. Do
  a live check with your own API key before recording.
- The 13-week cash forecast is a simple rolling model (opening balance + cumulative net
  movement vs. a minimum-threshold check) — it does not model financing arrangements, GST/TDS
  timing, or probability-weighted collections. This is stated in-app under the forecast.
- Supabase integration is optional and untested live (no network); the app defaults to local
  SQLite, per the brief's own instruction not to let Supabase block a working MVP.
- Anomaly flags are risk signals for human review — never a fraud determination.

---

## Environment variables (`.env`)

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | For live AI commentary | Get one free at https://aistudio.google.com/app/apikey |
| `GEMINI_MODEL` | No (defaults to `gemini-2.5-flash`) | Override the Gemini model |
| `SUPABASE_URL`, `SUPABASE_KEY` | No | Only if you want Supabase instead of local SQLite |

**Never commit your real `.env` file** — it's already in `.gitignore`.
