# ANA SmartLedger

**AI-Powered Ledger Scrutiny & Financial Exception Reporting**
Developed by **Arora Nakul & Associates** · [aroranakul.com](https://aroranakul.com)

> Individual capstone project, ICAI **AICA Level 2** certification course.

ANA SmartLedger is a lightweight Streamlit application that reduces the manual effort of ledger scrutiny in a
Chartered Accountancy practice. Python rules find exceptions in a general-ledger export. An optional AI provider,
Google Gemini or OpenAI, drafts an interpretation of those findings. A reviewer then accepts or rejects each one before Excel and
PDF reports are produced.

```
Upload  →  Validate  →  Analyse  →  AI Review  →  Export
(Python)   (Python)     (Python     (Gemini/      (Python:
                         rules)      masked data,  Excel + PDF)
                                     OpenAI,
                                     consent)
                 ↑ human-in-the-loop review of every finding ↑
```

This is an **AI-assisted automated workflow**: a fixed sequence of steps with a human reviewer. It is **not** an
autonomous or multi-agent system. All figures are calculated in Python, and the language model only interprets them.

---

## Features

| Area | What it does |
|---|---|
| Upload | Excel/CSV upload, **flexible column mapping** with auto-suggestion, one-click **synthetic demo data** |
| Validate | Date/amount parsing (Indian formats, `(1,000)`, `₹`), excluded-row reporting, mapping checks |
| Analyse | **10 deterministic checks**: duplicates, missing narration, missing voucher, unusually large vs ledger, round amounts, weekend, personal-expense keywords, negative amounts, both Dr & Cr, outside period |
| Risk | Base risk per category, escalated one level at/above the materiality threshold you set |
| Exposure | **Unique financial exposure**: a transaction with several flags is counted only once |
| Dashboard | Six KPI cards, a category bar chart, a risk donut chart, and a searchable, filterable exception register |
| Human review | Pending / Accepted for further verification / Rejected / Resolved, with reviewer remarks and bulk update |
| AI provider | Sidebar dropdown: **Gemini**, **OpenAI** or **Offline Mode**, with limited automatic retries (3 attempts, 2 s/4 s back-off) for temporary errors such as 503 and 429 |
| AI Review | The selected provider returns an executive summary, observations, accounting implications, procedures, client queries and corrective actions |
| Responsible AI | Party masking, identifier scrubbing, narrations excluded by default, payload preview, explicit consent, hallucination guard |
| Offline mode | Template text clearly labelled **"NOT AI-generated"** when no API key is set |
| Export | 5-sheet Excel workbook and a branded PDF report, generated in memory |

## Quick start (Windows 11)

1. Install **Python 3.10 or later** from python.org. Tick *"Add python.exe to PATH"* during installation.
2. Download or clone this folder.
3. *(Optional, for AI)* copy `.env.example` to `.env` and set `GEMINI_API_KEY=...` and/or `OPENAI_API_KEY=...`.
4. Double-click **`run.bat`**. On the first run it creates `.venv` and installs dependencies. After that it opens
   **http://localhost:8501**.
5. Click **Load demonstration data** and work through the five tabs.

To run the tests on Windows: `run.bat test`

### Manual start (any OS)

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

(On macOS or Linux, use `source .venv/bin/activate` instead.)

```bash
pip install -r requirements.txt
```

```bash
streamlit run app.py
```

## Project structure

```
ANA_SmartLedger/
├── app.py                      Streamlit UI (5-stage workflow)
├── requirements.txt  run.bat  README.md  LICENSE  .gitignore  .env.example  pytest.ini
├── .streamlit/config.toml      Theme (navy / white / gold)
├── modules/
│   ├── config.py               Branding, schema, rule metadata, ScrutinyConfig
│   ├── data_loader.py          File reading + column-mapping suggestion
│   ├── validator.py            Stage 2: validation & cleaning
│   ├── exception_engine.py     Stage 3: 10 deterministic rules, risk, exposure
│   ├── privacy.py              Masking, identifier scrubbing, AI payload
│   ├── ai_engine.py            Stage 4: Gemini/OpenAI calls, retries, JSON parsing, hallucination guard, offline mode
│   ├── report_common.py        Methodology, limitations, disclaimer text
│   ├── report_excel.py         Stage 5: 5-sheet workbook
│   ├── report_pdf.py           Stage 5: PDF report
│   ├── demo_data.py            Synthetic ledger + expected results
│   └── utils.py                Indian number formatting
├── prompts/                    system_prompt.md, analysis_prompt.md
├── sample_data/                demo_ledger.csv/.xlsx, expected_results.csv, generator script
├── sample_outputs/             Sample Excel/PDF reports, screenshots, test results
├── tests/                      64 pytest tests
└── documentation/              9 capstone documents
```

## Configuration

| Setting | Default | Where |
|---|---|---|
| Financial period | Most recent completed FY (demo: 01-Apr-2025 to 31-Mar-2026) | Sidebar |
| Materiality | INR 1,00,000 | Sidebar |
| Round-number test | ≥ INR 50,000 and a multiple of INR 10,000 | Sidebar |
| Large transaction | > 5 × ledger median and ≥ INR 10,000 | Sidebar |
| Weekend days | Saturday, Sunday | Sidebar |
| Personal keywords | personal, family, school fees, gold, vacation, ... | Sidebar |
| AI provider | Gemini | Sidebar → AI provider |
| Gemini model | `gemini-2.5-flash` | `GEMINI_MODEL` in `.env` |
| OpenAI model | `gpt-5.4-mini` (economical) | `OPENAI_MODEL` in `.env` |

## Testing

```bash
python -m pytest -v
```

This runs 64 tests covering valid and invalid uploads, duplicate detection, every exception rule, exposure
de-duplication, privacy masking, Gemini and OpenAI integration and retries (mocked), API failure handling, and Excel
and PDF generation. The demo ledger is also
checked against `sample_data/expected_results.csv`: all 57 planted exceptions are found, with no extra findings. See
`documentation/Testing_and_Validation.md`.

## What's new in v1.0.1

- **OpenAI** added as an alternative AI provider (`OPENAI_API_KEY`, `OPENAI_MODEL`; default `gpt-5.4-mini`).
- **Sidebar dropdown** to choose Gemini, OpenAI or Offline Mode.
- **Limited automatic retries** for temporary API errors (503 UNAVAILABLE, 429, 5xx, timeouts): 3 attempts in total,
  waiting 2 s and then 4 s. Permanent errors, such as an invalid key, are not retried.
- Privacy masking, payload preview, explicit consent, JSON output and the hallucination guard are unchanged and apply
  to both providers.
- The exception engine and UI layout are unchanged.

## Upgrading from v1.0.0 (Windows)

1. Close the running app (close its command window).
2. Rename your old folder (for example to `ANA_SmartLedger_old`), then unzip v1.0.1 in its place.
3. Copy your existing `.env` from the old folder into the new one. Add `OPENAI_API_KEY=...` if you want to use OpenAI.
4. Double-click `run.bat`. It detects the new version and installs the updated dependencies, including the `openai`
   package, automatically. This takes a few minutes the first time.
5. In the sidebar, choose **AI provider → OpenAI** (or Gemini, or Offline Mode).
6. *(Optional)* Run `run.bat test`. It should report 64 passed.

## Data privacy

- Uploaded data stays in the Streamlit session's memory. It is never written to disk, and **Clear all session data**
  removes it.
- The same safeguards apply to Gemini and OpenAI. Before any AI call, party names are tokenised (`Party-001`) and PAN, GSTIN, phone, e-mail, IFSC and account numbers
  are scrubbed. Raw narrations are excluded unless you authorise them, and the exact JSON is shown for your consent.
- API keys come only from environment variables or a session-only password field. They are never hard-coded.

## Disclaimer

Findings are **indicators requiring professional verification**. They are not confirmed errors, irregularities or
fraud. AI-assisted text may be inaccurate and must be reviewed by a qualified professional before anyone relies on it.
This tool supports professional judgement and does not replace it.

## License

MIT, © 2026 Arora Nakul & Associates.
