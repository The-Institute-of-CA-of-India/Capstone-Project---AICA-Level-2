# FinSight – AI Close & Audit Assistant

**ICAI AI Certification Course (AICA) Level 2 – Capstone Project (individual)**

Submitted by **CA Nilesh Ladha**, Chartered Accountant (Membership No. 063751) · Batch 116 (AICA-L2B116)

| | |
|---|---|
| **Live application** | **https://finsight-nilesh.streamlit.app** (opens in any browser; nothing to install) |
| **Video walkthrough** | **https://youtu.be/IONxdmYavfA** |
| **Presentation** | [docs/Capstone_Presentation.pptx](docs/Capstone_Presentation.pptx) |
| **Domain** | Accounting · Auditing · Financial analysis (MIS) |


---

## Declaration
I, the undersigned participant of the AICA Level 2 Certificate Course, declare that this project is my own work, prepared for the course. I understand that once submitted, the project becomes the property of The Institute of Chartered Accountants of India (ICAI). I consent to ICAI and AI in ICAI publishing it, in whole or in part, on its website or any other platform, for knowledge sharing, reference or any other use ICAI considers appropriate.

**AI assistance disclosure:** in the spirit of the course ("building with AI"), the solution was designed and coded with the help of an AI coding assistant (Anthropic Claude), under my direction and review. The application itself uses Google Gemini for narrative text. All figures are computed by deterministic code, and every AI output is reviewed by a Chartered Accountant.

*CA Nilesh Ladha · M. No. 063751 · Batch 116 (AICA-L2B116)*

---

## 1. Executive summary
Every month-end, finance teams compare actuals with the previous month, last year and budget, and then write variance commentary. Auditors separately test journals for duplicates, unusual entries and missed accruals. Most of this is still done with Excel filters and fixed "more than 10%" rules. Those rules raise false alarms for normal seasonal movements and miss small but abnormal changes.

**FinSight** reads 24 months of trial balances and GL transactions exported from any ERP or Tally. It **learns what is normal for each account**, flags only genuine exceptions, runs **machine-learning audit analytics**, forecasts the next months, and uses **generative AI** to draft variance commentary, audit observations and an executive summary. A Chartered Accountant accepts, edits or rejects every AI draft, with a full review trail. The output is a one-click **Word MIS and audit pack**.

## 2. Problem statement
1. **Fixed thresholds don't fit real accounts.** A ±10% rule flags power cost every summer and bonus every Diwali (false positives), but misses a 5% jump in normally stable salaries (false negative).
2. **Commentary takes time and varies in quality.** Explaining *why* an account moved means filtering GL detail by hand, and the result depends on who writes it.
3. **Audit tests are run ad hoc.** Duplicate payments (with vendor names spelt differently), missing monthly accruals, bills split below approval limits and unusual journals need separate manual tests, and are often skipped under close-time pressure.
4. **Trust and governance.** AI-generated text in financial reporting has to be traceable and reviewed before use.

## 3. Objectives
- Replace fixed thresholds with **history-based expectations** per account (seasonality and trend aware).
- **Explain variances automatically** from transaction-level drivers.
- Bundle the key **audit analytics** into one screen: ML anomaly scoring, exact and fuzzy duplicates, missing recurring entries, approval-limit splitting, Benford's Law.
- **Forecast** key accounts with confidence bands and measured accuracy.
- Use **generative AI responsibly**: figures computed by code, narrative drafted by AI, decisions made by a CA, everything logged.
- Deliver it as a **working web application** usable by any member without installation.

## 4. Solution overview
| Module | What it does | Technique |
|---|---|---|
| **Data & Mapping** | Upload COA / monthly TB / GL / budget (Excel or CSV). Handles Dr/Cr sign conventions and different column labels. AI suggests a Schedule III head for new accounts | Validation; Gemini with keyword fallback |
| **Dashboard** | KPI cards, revenue / expense / EBITDA trend, cost structure, ratios, receivable days, and a heatmap of how abnormal each account was each month. Monthly / Quarterly toggle | pandas, Plotly |
| **Variance Analysis** | Expected value and normal range for each account; Red / Amber / Green status; side-by-side comparison with a fixed Excel rule; drill-down to parties and largest entries; AI commentary | Seasonal-naive with trend; robust z-score (MAD) |
| **Trends & Forecast** | Seasonal profile, growth, seasonality strength, 1–6 month forecast with 80% / 95% bands, back-test accuracy | Holt-Winters exponential smoothing (statsmodels) |
| **Audit Analytics** | High-risk journals with plain-English reasons; exact and fuzzy duplicate payments; missing recurring entries; bills just below the approval limit; Benford's Law; AI-drafted audit observations | Isolation Forest (scikit-learn) plus red-flag rules; rapidfuzz; Nigrini MAD |
| **Ask Your Financials** | Plain-English Q&A, answered only from the loaded figures | Gemini with a compact, question-specific data pack |
| **Review & Report** | Accept / Edit / Reject every AI draft; review trail; one-click Word MIS and audit pack | python-docx |
| **Save my work** | Private cloud workspace (name + passcode). Decisions are saved and restored on any device | Supabase (PostgreSQL) via REST |

## 5. How it works (methodology)
- **Expected value:** the same period last year, adjusted by recent growth (median of the last 3 months vs the same 3 months a year earlier). The **normal range** is the robust standard deviation of the account's past deviations. Red = more than 3σ and material; Amber = more than 2σ and material. Results with less than a year of history are labelled *low confidence*.
- **Anomaly score (0–100):** 50% Isolation Forest (unsupervised machine learning on amount relative to the account, posting day and time, round sums, user rarity, party-account familiarity, narration length, days to month-end) + 50% audit red-flag rules. Every flag lists its reasons.
- **Fuzzy duplicates:** the same amount (±0.5%) within 90 days, where party names match after removing words like Pvt / Ltd / Engg (≥ 80% similarity) and invoice numbers match ignoring punctuation (≥ 90%).
- **Missing accruals:** recurring (account, party) pairs are learned from history (present in ≥ 80% of months with stable amounts). Any month without the expected entry is flagged.
- **Generative AI:** Gemini receives only the computed figures and the specific transactions involved, and is instructed never to invent numbers. Commentary uses Gemini 4 Hydrogen; chat uses Gemini Flash-Lite (higher free allowance). If the AI is unavailable, built-in templates keep the app working.

## 6. Technology
Python 3.12 · Streamlit · pandas · NumPy · scikit-learn · statsmodels · Plotly · rapidfuzz · python-docx · matplotlib · Google Gemini API (`google-genai`) · Supabase · Streamlit Community Cloud (hosting) · Docker (for self-hosting)

## 7. Results on test data
The app includes **24 months (Apr-2024 to Mar-2026)** of realistic dummy data for a fictional manufacturer, *Shakti Precision Components Pvt Ltd*: 49 GL accounts and **8,006 journal lines**, with control issues deliberately planted to test detection.

| Test | Result |
|---|---|
| Planted control issues detected | **8 of 8**: exact duplicate; fuzzy duplicate ("ABC Engineering Works" vs "A.B.C. Engg. Works"); missing rent accrual (Feb-2026); ₹5,00,000 Sunday 11:42 pm "adjustment" by a temporary user; ₹8.5 lakh one-off repair; new unmapped account; 5 bills split just below the ₹50,000 approval limit; abnormal salary increase |
| **False alarms avoided, Oct-2025** (Diwali bonus and festive sales) | Fixed >10% Excel rule: **12 flags**. FinSight: **0 flags**, because the seasonality is expected |
| Genuine exceptions, Mar-2026 | 3 Red + 1 Amber, each with transaction-level drivers and AI commentary |
| Duplicate payments | 1 exact + 1 fuzzy pair; **₹4,20,500 at risk** |
| Highest-risk journal (ML + rules) | ₹5,00,000 Misc. Expenses "adjustment", scored highest with six reasons listed |
| Forecast accuracy (Sales – Domestic, last 3 months held out) | **MAPE 8.5%**, about 92% accuracy |
| Benford's Law (8,006 amounts) | MAD 0.0072, *acceptable conformity* |
| Live deployment checks | AI commentary ✔ · AI chat ✔ · cloud save to Supabase ✔ · restore in a new browser ✔ · Word MIS pack ✔ |

### Performance on larger data
The analytics engine was run on enlarged synthetic GLs (the demo GL replicated with varied amounts, dates and unique invoice numbers), on a cloud Linux machine with Python 3.13. All four GL-based audit tests (ML scoring, duplicates, missing accruals, Benford's Law and approval-limit splitting) ran on every line, not a sample.

| GL lines | Load Excel | Variance + trends | ML risk scoring | Duplicates | Other audit tests | Total analysis | Peak memory |
|---|---|---|---|---|---|---|---|
| 8,006 (demo) | 0.5 s | 1.5 s | 3.4 s | 0.2 s | 0.3 s | 5.5 s | 0.3 GB |
| 96,072 | 6.7 s | 1.6 s | 12.3 s | 1.7 s | 1.5 s | 17.0 s | 0.7 GB |
| 200,150 | 13.6 s | 1.5 s | 22.8 s | 4.9 s | 2.4 s | 31.6 s | 1.1 GB |

During this test, duplicate detection was re-engineered: it now compares only payments whose invoice numbers share the same digits (INV-1042, INV1042 and inv 01042 all reduce to 1042). That took it from 243 s to 5 s at 200,000 lines, with identical results on the demo data. Results are computed once per session and cached, so moving between pages is instant. On the free hosting tier (about 1 GB of memory), keep uploads to about 100,000 GL lines; larger files run on a laptop or server.

### Sample output
`docs/Sample_MIS_Pack_Mar-2026.docx` is the Word MIS & audit pack generated from the demo data for Mar-2026. It was produced with the offline templates, so it shows exactly what the engine computes. In the live app, Gemini writes the narrative and the reviewer's decisions appear in the review log.

## 8. Responsible AI, controls and limitations
- **Human in the loop:** AI never posts entries or changes figures. Every AI draft is accepted, edited or rejected by a named reviewer, with a timestamped review trail, in line with ISO/IEC 42001 principles of oversight, transparency and traceability.
- **Data minimisation:** only aggregated figures and the specific entries being explained are sent to the AI.
- **Use dummy or anonymised data only.** On the Gemini free tier, Google may use prompts to improve its products.
- **Security:** API keys are kept in the hosting platform's encrypted secrets, never in code. The database table is protected by Row Level Security, and only the server can access it. Each user's workspace is a one-way hash of name + passcode.
- **Resilience:** if the AI or the database is unavailable (free-tier limits, paused project), the app keeps working with offline templates and session saving.
### Limitations
- **History needed.** History-based expectations need at least 12–15 months of data. With less, results are labelled *low confidence* and the heatmap stays blank.
- **Statistical, not judgemental.** FinSight finds what is unusual, not what is wrong. A flagged item may be legitimate (a planned overhaul, a new contract); that is why the CA reviews every flag.
- **Consistent errors are not seen.** If the same wrong amount is booked every month, it becomes "normal" for that account. A missing accrual is caught only for entries that were recurring in history.
- **Fuzzy duplicates need matching invoice digits.** A duplicate keyed with a different invoice number entirely (not just different formatting) is not detected; exact duplicates of party, invoice and amount always are.
- **The ML score depends on the data.** The Isolation Forest flags the most unusual 1% of entries plus rule-based red flags; in a very clean GL, some flagged entries will be routine.
- **Upload format.** Files must follow the templates (column names are matched flexibly, Dr/Cr signs are normalised). `.xls`, `.xlsb` and password-protected files must be saved as `.xlsx` or CSV first. Balance-sheet analysis is limited to receivable days.
- **Free-tier services.** Gemini's free allowance is about 20 requests a day on the premium models and 500 on Flash-Lite. The app sleeps when idle, and the Supabase project pauses after about a week without use. Each degrades gracefully to offline templates and session saving.
- **AI text needs review.** Gemini may phrase things imperfectly or draw a weak inference, even though it receives only computed figures; AI output is analytical support, not an audit opinion.
- **Prototype security.** There is no user login. Workspaces are protected only by name and passcode. Real client data needs single sign-on, a DPDP Act review and an organisation's own AI agreement.

## 9. Benefits to the profession and future scope
- **Benefits:** a faster month-end close; consistent, evidence-based commentary; continuous audit analytics for small and mid-size firms without expensive software; an approach that complements the ERP rather than replacing it.
- **Future scope:** direct connectors to Tally / ERP APIs; member single sign-on and an ICAI-hosted deployment; GST and TDS reconciliation modules; Ind AS disclosure checks; multi-entity consolidation; learning from reviewers' edits to improve commentary.

## 10. Conclusion
FinSight shows how a Chartered Accountant can **build**, not just use, an AI solution: classical statistics and machine learning decide *what* is unusual, generative AI explains *why*, and the CA remains accountable for *what is reported*. The working application is live and can be adopted on any organisation's own infrastructure.

---

## How to use

### Evaluators (no installation)
Open **https://finsight-nilesh.streamlit.app** and follow the **3-minute guided tour** on the home page. The app sleeps when idle; if you see *"This app has gone to sleep"*, click **Yes, get this app back up** and wait about 30 seconds.

### Run on a laptop (Windows)
Double-click `run_app.bat`. The first run installs everything in 3–5 minutes. Optional keys go in a `.env` file (see `.env.example`).

### Run on a server (for ICAI or any organisation)
```
docker build -t finsight .
docker run -p 8501:8501 -e GEMINI_API_KEY=<key> -e SUPABASE_URL=<url> -e SUPABASE_KEY=<secret key> finsight
```
All settings are optional:
- `GEMINI_API_KEY` enables the AI narrative; `GEMINI_MODEL` overrides the commentary model.
- `SUPABASE_URL` + `SUPABASE_KEY` enable cloud saving (see `SUPABASE_SETUP.md`).
- `AI_CALLS_PER_SESSION` (default 25) caps AI calls per visitor.

Before members upload real client data, add single sign-on and complete a DPDP Act / information-security review.

## Files in this folder
| File / folder | Purpose |
|---|---|
| `app.py` | The application (Streamlit, 7 pages). The only file needed to run it, with `engine/` |
| `engine/` | Analytics, AI, reporting and storage modules (see Project structure) |
| `data/` | Demo data: chart of accounts, 24 monthly trial balances, 8,006 GL lines, budget (all fictional) |
| `generate_data.py` | Rebuilds the demo data, including the planted control issues |
| `docs/Capstone_Presentation.pptx` | Project presentation |
| `docs/Sample_MIS_Pack_Mar-2026.docx` | Sample output: Word MIS & audit pack for Mar-2026 |
| `requirements.txt` | Python libraries |
| `run_app.bat` | One-click start on Windows |
| `Dockerfile` | Run on any server |
| `DEPLOY.md`, `SUPABASE_SETUP.md` | Deployment and cloud-saving guides |
| `.env.example`, `.streamlit/` | Settings templates (no keys included) |

All data is synthetic. No API keys or confidential information are included.

## Project structure
```
app.py               Streamlit user interface (7 pages)
generate_data.py     Dummy data generator (24 months, planted issues)
engine/loader.py     Load, validate and normalise uploads; monthly / quarterly P&L
engine/variance.py   History-based variance, z-scores and drivers
engine/trends.py     Seasonality, Holt-Winters forecast, back-test
engine/anomalies.py  Isolation Forest + red-flag rules, Benford, approval-limit splitting
engine/duplicates.py Exact and fuzzy duplicate payments
engine/recurring.py  Learned recurring entries and missing accruals
engine/ai.py         Gemini prompts, model selection, quota handling, offline fallbacks
engine/report.py     Word MIS & audit pack, review log
engine/storage.py    Supabase cloud workspaces
data/                Sample data (fictional company)
DEPLOY.md, SUPABASE_SETUP.md, Dockerfile   Deployment guides
```
