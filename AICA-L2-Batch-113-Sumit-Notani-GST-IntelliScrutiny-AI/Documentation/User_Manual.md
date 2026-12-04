# User Manual – GST IntelliScrutiny AI v3.0

## 1. Installation (one time)
1. Install Python 3.11–3.13 from https://www.python.org/downloads/ and tick **Add python.exe to PATH**.
2. Extract the ZIP (for example to `C:\GST_IntelliScrutiny_AI`).
3. Open `Application` and double-click `install.bat`. It creates a private `.venv` and installs the packages, which takes about 3–5 minutes with internet.

## 2. Launch
Double-click `run_app.bat`. A console window opens and your browser shows **http://127.0.0.1:8501**. Keep the console open while you work; closing it stops the app.
The synthetic demonstration case loads automatically.

## 3. Configure Gemini (optional, for the AI features)
1. Visit https://aistudio.google.com/apikey → **Create API key** → copy it.
2. In the app, open **⚙️ API Settings** → paste the key (it is masked and kept only for this session).
3. Model: `gemini-3.5-flash-lite` (recommended, tested). `gemini-3.5-flash-lite` is also offered but may be busy at peak times (new API keys cannot use the older gemini-2.5 models), or *Custom…* for another model your key supports.
4. Keep **Mask identifiers** ON. Tick the confirmation that the data is synthetic/de-identified or that you are authorised.
5. Click **Test connection**. A green status in the sidebar confirms it works.

## 4. Running the demonstration case
| Step | Page | Action | Expected result |
|---|---|---|---|
| 1 | 🏠 Dashboard | Review the cards and charts | Total discrepancy ₹2,35,000 · verified adjustments ₹2,10,000 · unresolved ₹25,000 · 89.36% |
| 2 | 📄 Notice Analyzer | Click **Use bundled synthetic ASMT-10 notice** → **Analyse with Gemini AI** (or Offline extraction) | Particulars filled; AI issues listed |
| 3 | 📄 Notice Analyzer | Check every field and correct it if needed → **Save as verified particulars** | Status "Verified by user" |
| 4 | 🧮 Reconciliation | **Use bundled synthetic data** (FY 2023-24) | Summary, head-wise tabs, line items, flags (O-A4 not counted – evidence pending) |
| 5 | 🧮 Reconciliation | **Explain with Gemini AI** | Narrative explanation quoting engine figures |
| 6 | ⚖️ Legal Research | Click a quick query, e.g. *Excess ITC in GSTR-3B compared to GSTR-2B* → **Research** | Grounded answer with [S1]… citations; references with verification status |
| 7 | ✍️ Reply Generator | Enter your explanations → **Generate AI draft reply** (or the offline template) | 13-part draft; verification checks shown |
| 8 | ✍️ Reply Generator | Edit the draft → optionally **AI verification of draft** | Findings list |
| 9 | 📥 Reports | Add observations → download Excel and PDF → tick the review confirmation → download Word | Three files downloaded |

## 5. Using your own (synthetic or de-identified) data
* Download the **blank CSV template** on the Reconciliation page, or copy `Sample_Inputs/sample.csv`.
* One row per figure. Reported rows: `GSTR1`, `GSTR3B` (category OUTWARD); `GSTR3B_ITC` and `GSTR2B` or `GSTR2A` (category ITC). Several rows of the same type, such as monthly figures, are added together.
* Adjustment rows: `AMENDMENT`, `CREDIT_NOTE`, `TIMING`, `REVERSAL`, `RECLAIM`, `OTHER`, entered as **positive** amounts. They count only when `evidence_ref` is filled and `evidence_status` = `VERIFIED`.
* Excel (.xlsx) with the same column headings is also accepted.

## 6. Understanding the results
* **Gross discrepancy** = GSTR-1 − GSTR-3B (outward) or GSTR-3B ITC − GSTR-2B/2A (ITC). It is considered only when adverse; otherwise it is reported as no adverse discrepancy.
* **Unresolved** = gross − verified adjustments. **Reconciled %** = verified adjustments ÷ gross × 100. This shows N/A when gross is zero.
* **Claimed but not counted** = explanations without verified evidence. These are shown, never silently accepted.
* Flags: ERROR (row excluded or category not reconciled), WARNING (needs review), INFO.

## 7. Good practice
Never upload real client data without written authorisation. Never show the API key on screen. Always review and edit drafts. Replies are never filed automatically; you file them yourself on the GST portal after review.
