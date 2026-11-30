# User Manual: ANA SmartLedger

## 1. Installation (Windows 11)

1. Install Python 3.10 or later from python.org. Tick **"Add python.exe to PATH"** during installation.
2. Extract or clone the project folder, for example `C:\ANA_SmartLedger`.
3. *(Optional)* To enable AI, copy `.env.example` to `.env`, open it in Notepad and set `GEMINI_API_KEY=<your key>`
   (from Google AI Studio) and/or `OPENAI_API_KEY=<your key>` (from platform.openai.com). The models can be changed
   with `GEMINI_MODEL` and `OPENAI_MODEL`.
4. Double-click **`run.bat`**. The first run creates a virtual environment and installs packages, which takes a few
   minutes. Your browser then opens at `http://localhost:8501`.

To stop the app, close the command window or press `Ctrl+C` in it.

## 2. Preparing your ledger

Export the ledger to Excel or CSV with one row per entry and a header row. The recommended columns are:

| Field | Required | Notes |
|---|---|---|
| Transaction date | Yes | DD-MM-YYYY or an Excel date |
| Voucher number | No* | |
| Ledger name | Yes | |
| Party name | No* | |
| Narration | No* | |
| Debit | Yes | Commas, ₹ and `(1,000)` negatives are accepted |
| Credit | Yes | Blank is treated as 0 |

\* If an optional column is missing, the related check is skipped and a warning is shown.

## 3. The sidebar: engagement settings

- **Entity / client name** and **Reviewer name** are printed on the reports and are never sent to the AI.
- **Period from / to** sets the financial period used by the out-of-period test.
- **Thresholds:**
  - Materiality, which escalates risk.
  - Round-number minimum and base.
  - The large-transaction multiple of the ledger median, and its minimum amount.
  - Weekend days.
  - Personal-expense keywords.
  - The checks that are enabled.
- **AI settings:** choose the **AI provider**: Gemini, OpenAI or Offline Mode. The panel shows whether a key was loaded
  and which model will be used. You can also paste a key for this session only. Offline Mode sends nothing to any
  service.
- **Clear all session data** removes everything from memory.

Changing a threshold re-runs the analysis immediately. Review statuses you have already set are kept.

## 4. The five stages

### ① Upload

Upload your file, or click **Load demonstration data**. Check the preview, then confirm or adjust the **column
mapping** (fields marked * are required) and click **Confirm mapping & validate**.

### ② Validate

This tab shows rows received, analysed and excluded, the date range, the number of ledgers and parties, and the debit
and credit totals. Read any warnings, for example about rows excluded for unreadable dates.

### ③ Analyse

- **KPI cards:**
  - Total transactions
  - Total value
  - Unique transactions flagged
  - Total exceptions
  - High-risk exceptions
  - Unique financial exposure, where each transaction is counted once
- **Charts:** exceptions by category, and risk distribution.
- **Exception register:** search, and filter by category, risk or status. Edit **Status** and **Reviewer remarks**
  directly in the table. Use **Bulk update** to set the status of every finding currently shown.
- **Review status:** a progress bar and the count for each status.

### ④ AI Review

1. Read the privacy panel, which shows what will and will not be sent. Optionally authorise masked narrations, and
   choose how many findings to include.
2. Expand **View exact JSON payload** to inspect it.
3. Tick the authorisation box (it names the selected provider), then click **Generate AI interpretation**. Without a key, use **Generate offline
   observations**, which are labelled NOT AI-generated.
4. Read the output and any **hallucination guard** warnings. Party tokens are re-identified locally, and you can turn
   this off.
5. Tick the reviewer confirmation box.

Temporary errors (for example 503 UNAVAILABLE or 429) are retried automatically, up to 3 attempts in total. If the
call still fails, an error is shown and nothing is generated. You can retry later, switch provider in the sidebar, or
use offline mode.

### ⑤ Export

Click **Prepare reports**, then download:

- **Excel workbook:** Executive Summary, Exception Register, Client Queries, Review Status and Analysis Methodology.
- **PDF report:** scope, executive summary, exception summary, AI-assisted observations, recommended actions, review
  status, methodology, limitations and disclaimer.

In the reports, [D] marks deterministic content, [AI] marks content from the selected AI provider (Gemini or OpenAI) and [T] marks offline template content.

## 5. Troubleshooting

| Issue | Fix |
|---|---|
| "Python was not found" | Reinstall Python with "Add to PATH" ticked |
| Dependencies fail to install | Check your internet or proxy settings, then delete `.venv` and re-run |
| "Required column(s) not mapped" | Select the correct source column for Date, Ledger, Debit and Credit |
| Many rows excluded | Check the date format and the mapping |
| AI button disabled | Add an API key and tick the consent box |
| "Gemini/OpenAI API call failed" | Check the key, quota, network and model name (`GEMINI_MODEL` / `OPENAI_MODEL`) |
| "temporary error persisted after retries" (e.g. 503) | The provider is overloaded: wait a few minutes, or select the other provider in the sidebar |
| OpenAI says the model is not found | Set `OPENAI_MODEL` in `.env` to a model your account offers |
| Port 8501 in use | Run `python -m streamlit run app.py --server.port 8502` |
