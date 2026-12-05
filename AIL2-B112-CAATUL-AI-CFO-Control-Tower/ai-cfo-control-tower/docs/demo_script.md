# Zoom Demo Script — AI-Powered CFO Finance Control Tower

**Target length: 10–15 minutes.** Record with `streamlit run app.py` already running and the
sample data pre-loaded in a browser tab you can switch to, so you aren't waiting on uploads
on camera. Have your `.env` configured with a real `GEMINI_API_KEY` beforehand so the AI
commentary buttons show live Gemini output, not the offline fallback.

---

### 1. Introduction and business problem (~1 min)

> "Finance teams at mid-size companies — including CAs, CFOs and Financial Controllers —
> spend a lot of manual effort on three recurring tasks: checking the General Ledger for
> errors, producing the monthly MIS pack with variance commentary, and tracking cash flow and
> collections. This project — the AI-Powered CFO Finance Control Tower — uses Python for the
> actual financial calculations, and Google's Gemini API purely to explain and narrate those
> already-computed numbers in natural language. I'll walk through all four modules using a
> synthetic dataset I generated for a fictional company, ABC Industries Private Limited."

### 2. Technology stack and architecture (~1 min)

> "The backend is pure Python and pandas — every number you'll see is computed
> deterministically before any AI call happens. Gemini is only ever given the finished
> figures and asked to narrate them, with an explicit instruction never to invent a cause or
> label something as fraud. The frontend is Streamlit. For resilience, if Gemini isn't
> configured or the network drops, every module falls back to an offline summary built from
> the same computed data — the app never just breaks."

*(Show `docs/architecture.png` briefly.)*

### 3. Journal Entry Auditor (~2 min)

- Navigate to **Module 1**, click **"Use sample data"**, click **Analyze**.
- Point out the KPI row (total entries, flagged count, risk split).
- Scroll the exception table — highlight one **High** risk duplicate and one **Medium**
  round-figure entry.
- Click **"Generate AI commentary"** — read out 1-2 lines of the live Gemini explanation.
- Click **Download Exception Report** to show the Excel export.

> "This dataset has deliberately seeded anomalies so the detector has something real to
> catch — duplicates, round-figure postings, weekend postings, and so on — and it's catching
> 94% of them at a low false-positive rate, which I verified with an automated test, not just
> by eye."

### 4. MIS and Variance Analyst (~2 min)

- Navigate to **Module 2**, use sample data for all three files, click **Analyze**.
- Show the Key Ratios row and the Month-on-Month variance table.
- Point to the **Other Operating Expenses** line — the largest adverse driver.
- Type a question: *"Why did EBITDA decline?"* — show both the instant Python quick-answer
  and the Gemini-generated full commentary.
- Show the Budget vs Actual table and the bar chart of significant movements.

### 5. Cash Flow and Working Capital Intelligence (~2 min)

- Navigate to **Module 3**, use sample data, click **Analyze**.
- Point out the two concentrated **government clients** flagged under "Major Customer
  Exposures" — a realistic risk for a BPO serving government clients with slower payment
  cycles.
- Show the 13-week forecast chart — the dip around weeks 7-9 breaching the minimum cash
  threshold.
- Read the Python-derived recommendation, then generate the AI liquidity note.

### 6. CFO Executive Assistant (~3 min)

- Navigate to **Module 4**.
- Click 2-3 of the suggested-question buttons (e.g. *"What are the five most significant
  financial risks?"*, *"Which customers require immediate collection follow-up?"*).
- Emphasize: *"This assistant only ever answers from what Modules 1-3 have already
  computed this session — if I ask something outside that, it says so rather than guessing."*
  Demonstrate this by asking something unrelated/unanswerable from the data.

### 7. Business benefits and conclusion (~1 min)

> "For a finance team, this cuts the manual-review time on GL exceptions and MIS commentary,
> gives an always-on cash flow early-warning signal, and lets any team member ask the data
> questions directly instead of waiting on a report. Everything Gemini says is explicitly
> grounded in numbers Python already computed — it's an explainability layer, not a black box.
> That's the AI-Powered CFO Finance Control Tower."

---

## Pre-recording checklist

- [ ] `.env` has a real `GEMINI_API_KEY` (test one AI button beforehand — if it's still
      showing "offline mode", the key isn't being picked up)
- [ ] `streamlit run app.py` launches without errors
- [ ] Sample data buttons work on all four pages
- [ ] Screen resolution wide enough that tables aren't cut off
- [ ] GitHub repo is pushed and public/accessible to the reviewer *before* you submit the link
