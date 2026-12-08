# Invoice Vouching Assistant

**AI-assisted vouching of GST purchase invoices**
Capstone project: ICAI AICA Level 2

| | |
|---|---|
| **Author** | Balasubramaniyam B N |
| **ICAI Membership No.** | 217019 |
| **Programme** | ICAI AICA Level 2 (capstone project) |

> Demo uses synthetic data only. AI output is reviewed by the auditor.

---

## 1. Problem statement

Vouching purchase invoices is one of the most time-consuming steps in a statutory or
tax audit. For every invoice selected, the audit team opens the document, copies the vendor,
GSTINs, invoice number, date and amounts into a working paper, and then checks it by hand:

- Is the GSTIN valid?
- Do the taxable value and taxes add up to the invoice total?
- Is the right tax charged: CGST + SGST within a state, IGST between states?
- Has the same invoice already been booked?
- Is anything unusual, such as an invoice dated on a Sunday or a suspiciously round total?

Done manually, this is slow and repetitive, and errors are easy to miss when hundreds of
invoices are involved. The documentation is also inconsistent from one team member to the next.

**This project automates the mechanical part.** It reads each invoice with Claude's vision
capability, runs seven rule-based audit checks, sorts each invoice into Passed, Review or
Flagged, drafts a one-line audit remark for each exception, and exports an Excel vouching
sheet. The auditor's time goes to judging the exceptions rather than copying data.
The auditor still reviews and signs off every result.

---

## 2. Features

### Invoice extraction with Claude vision
- Drag-and-drop upload of several invoices at once (PDF, JPG, PNG, GIF or WebP), with a progress bar for each file.
- Each file is sent to the Claude API (`claude-sonnet-5-5`), which reads the document and returns
  11 fields through a strict tool schema (`record_invoice`): vendor name, vendor GSTIN, buyer GSTIN,
  invoice no., invoice date (YYYY-MM-DD), taxable value, CGST, SGST, IGST, total and description.
- The prompt tells the model to copy values **exactly as printed** and not to correct them,
  so that errors on the invoice reach the audit checks instead of being silently fixed.

### Seven audit checks (`checks.py`)

| # | Check | Severity |
|---|---|---|
| 1 | GSTIN format (`^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`) **and mod-36 checksum** of the 15th character, for vendor and buyer | Error |
| 2 | Taxable value + CGST + SGST + IGST = invoice total (within Rs 1) | Error |
| 3 | Same state code in both GSTINs → CGST + SGST and no IGST; different states → IGST only | Error |
| 4 | CGST equals SGST | Error |
| 5 | No duplicate vendor GSTIN + invoice number (across all uploads) | Error |
| 6 | Invoice dated on a Sunday | Warning |
| 7 | Round-figure total (exact multiple of Rs 1,000) | Warning |

The checksum (check 1) catches GSTINs that look correct but have a wrong last character.
A pattern check alone misses these.

### Status for each invoice
- 🟢 **Passed**: no exceptions.
- 🟠 **Review**: warnings only (Sunday date, round-figure total).
- 🔴 **Flagged**: any error (GSTIN, totals, tax type, CGST/SGST, duplicate), or a file that could not be read.

### AI audit remarks
For each invoice with an exception, a short second Claude call drafts a **one-line remark in
working-paper style** that states the exception and the follow-up action. For example:

> *Intra-state supply (Karnataka, state 29) but IGST Rs 11,160 charged instead of CGST+SGST;
> ITC eligibility doubtful. Obtain corrected invoice/credit note from vendor; hold ITC claim
> pending resolution.*

Remarks are marked in the UI as AI-drafted and to be reviewed by the auditor.

### Web dashboard
- Summary cards: total invoices, Passed, Review, Flagged and total invoice value (Rs, Indian number format).
- An invoice table with vendor, invoice no., date, total, a coloured status badge and the audit remark, filterable by status.
- Clicking a row opens a detail panel with every extracted field and the result of each of the seven checks.
- A **Reset** button clears the database, after a confirmation.

### Excel vouching sheet
**Download Excel** (`GET /export`) produces an `.xlsx` workbook with two sheets:
- **Summary**: counts by status, total value, and exceptions per check.
- **Vouching Sheet**: one row per invoice with all extracted fields, a colour-coded
  Pass / Warning / Fail column for each check, the overall status, the flag messages, the
  AI remark, and a blank *Reviewed by / Date* column for the auditor's sign-off.

### Reliability and error handling
- **Retry with delay:** rate-limit (429), overload (529), server-error and connection
  failures are retried up to 3 times with exponential backoff (about 0.5 s, 1 s, 2 s), and the
  API's `retry-after` header is honoured.
- If the API is still busy after the retries, the file is **not** recorded as a Flagged
  invoice. The UI lists it as "Not processed, upload again" and the rest of the batch continues.
- **API key errors:** on page load and before each upload, the app checks the key with a free
  API call. If the key is missing, invalid or lacks permission, a red banner explains what to fix
  (`.env`, then restart), and the upload stops instead of failing every file.
- A failure on one file (unreadable or unsupported type) is recorded and the rest of the batch continues.

---

## 3. Mapping to AICA Level 2 modules

| AICA L2 module | Where it is applied in this project |
|---|---|
| **AI agents and prompting** | A structured-output tool (`record_invoice`) with a strict JSON schema; an extraction prompt that copies values exactly as printed and does not correct them; a system prompt that has the model write a one-line working-paper remark from the check results. |
| **API** | Claude Messages API through the official `anthropic` Python SDK: base64 document and image input, tool use, retry and error handling, and a key check via the Models API. The app's own REST API is built with FastAPI (`/upload`, `/invoices`, `/export`, `/reset`, `/api-status`). |
| **Computer vision** | Claude reads PDF and image invoices directly and returns fields from the visual layout, with no separate OCR step or templates for each vendor. |
| **Python** | Rule-based audit checks (`checks.py`), the GSTIN checksum algorithm (`gstin.py`), SQLite storage (`db.py`), the Excel report with `openpyxl` (`export.py`), synthetic test invoices with `reportlab` (`make_samples.py`), and 94 `pytest` tests. |
| **Full-stack web app with local hosting** | A FastAPI backend served locally with Uvicorn; a single-page HTML/CSS/JavaScript front end with drag-and-drop upload, live progress, filters, a detail panel and a download; and a SQLite database, all running on `http://127.0.0.1:8000`. |

---

## 4. Tech stack

| Layer | Technology |
|---|---|
| AI model | Claude Sonnet 5.5 (`claude-sonnet-5-5`) via the Anthropic Python SDK |
| Backend | Python 3, FastAPI, Uvicorn, python-multipart, python-dotenv |
| Storage | SQLite (Python standard library `sqlite3`) |
| Reports | openpyxl (Excel vouching sheet) |
| Front end | HTML, CSS, vanilla JavaScript (single file, no build step) |
| Sample data | reportlab (generates the synthetic GST invoice PDFs) |
| Testing | pytest, FastAPI TestClient |

Built and tested on Windows 11 with Python 3.14.

---

## 5. Architecture

```mermaid
flowchart LR
    A["Browser<br/>(static/index.html)"] -->|"upload invoice<br/>PDF / image"| B["FastAPI<br/>(main.py)"]
    B -->|"document + record_invoice tool"| C["Claude API<br/>(extractor.py)"]
    C -->|"11 extracted fields"| D["7 audit checks<br/>(checks.py, gstin.py)"]
    D -->|"fields, flags,<br/>AI remark"| E[("SQLite<br/>(db.py)")]
    E -->|"GET /export"| F["Excel vouching sheet<br/>(export.py)"]
```

For flagged invoices, a second short Claude call drafts the audit remark before the
result is saved.

### Project structure

```
├── main.py            FastAPI app: page, upload, invoices, export, reset, API status
├── extractor.py       Claude API calls: invoice extraction, audit remark, key check, retries
├── checks.py          The 7 audit checks and the Passed / Review / Flagged rules
├── gstin.py           GSTIN format and mod-36 checksum helpers
├── db.py              SQLite storage for invoices and flags
├── export.py          Excel vouching sheet (openpyxl)
├── make_samples.py    Generates the 12 synthetic GST invoices
├── static/index.html  Front end (single page)
├── tests/             pytest suite (94 tests)
├── sample_invoices/   12 synthetic invoice PDFs
├── screenshots/       Screenshots for this README
├── requirements.txt
├── .env.example       Template for the API key
└── pytest.ini
```

---

## 6. Setup on Windows

You need Python 3.10 or later and an Anthropic API key.

```powershell
# 1. Open PowerShell in the project folder
cd C:\path\to\Balasubramaniyam-BN-Invoice-Vouching-Assistant

# 2. Create and activate a virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1
#   (if scripts are blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned)

# 3. Install the dependencies
pip install -r requirements.txt

# 4. Create .env from the template, then put your API key in it
copy .env.example .env
notepad .env

# 5. Start the server
uvicorn main:app --reload
```

6. Open **http://127.0.0.1:8000** in your browser.
7. Drag the 12 files from `sample_invoices/` onto the upload area.

If you change the API key in `.env`, restart the server. `--reload` only watches `.py` files.

To regenerate the sample invoices and their answer key (`sample_answer_key.json`):

```powershell
python make_samples.py
```

---

## 7. Sample data and expected results

`sample_invoices/` contains 12 synthetic GST invoices. The vendors, buyer, PANs and GSTINs are
fictional; the GSTINs are generated with valid checksums, except where an error was planted.
Eight are correct and four each contain one planted error:

| File | Planted error | Result |
|---|---|---|
| INV_01–05, 07, 08 | none | 🟢 Passed |
| INV_06 | none, but genuinely dated on a Sunday (19-07-2026) | 🟠 Review |
| INV_09 | Taxable value + taxes ≠ total (overstated by Rs 900) | 🔴 Flagged (totals) |
| INV_10 | IGST charged although vendor and buyer are both in Karnataka | 🔴 Flagged (tax type) |
| INV_11 | Invoice number repeated from the same vendor (same as INV_05) | 🔴 Flagged (duplicate) |
| INV_12 | Vendor GSTIN with a wrong check character | 🔴 Flagged (GSTIN) |

**Expected totals: 12 invoices, 7 Passed, 1 Review, 4 Flagged, total value Rs 21,17,668.00.**
Two full runs on the live app (Reset, then upload all 12) gave exactly these results, with
each file carrying only its expected flag. The round-figure check flagged no correct invoice.

---

## 8. Screenshots

All screenshots are from the 12 synthetic sample invoices.

### Dashboard
*Summary cards showing 12 invoices (7 Passed, 1 Review, 4 Flagged, Rs 21,17,668.00) and the unfiltered invoice table, with the first six rows visible: green Passed badges with "No exceptions" and INV_06 in amber Review for its Sunday date.*

![Dashboard](screenshots/1-dashboard.png)

### Flagged invoices
*The four planted errors flagged in red: total mismatch (INV_09), IGST on an intra-state supply (INV_10), duplicate invoice number (INV_11) and invalid GSTIN checksum (INV_12).*

![Flagged invoices](screenshots/2-flagged.png)

### Invoice detail panel
*The detail panel for Nilgiri Print House (INV_12), showing the extracted fields and the GSTIN check failing on its check character while the totals and tax-type checks pass.*

![Invoice detail panel](screenshots/3-detail.png)

### Excel vouching sheet
*The Summary sheet of the Excel export, showing counts by status, total value, and exceptions per check.*

![Excel vouching sheet](screenshots/4-excel.png)

---

## 9. Test results

```
python make_samples.py     # creates sample_answer_key.json, used by one test
python -m pytest
94 passed
```

On a fresh clone, running `python -m pytest` before `make_samples.py` gives
**93 passed, 1 skipped**: the skipped test needs `sample_answer_key.json`.

| Test file | Tests | Covers |
|---|---|---|
| `tests/test_checks.py` | 60 | Every check passing and failing, edge cases (case, spaces, missing values, Rs 1 tolerance, paise), the GSTIN checksum, and all 12 sample invoices against the answer key |
| `tests/test_frontend_api.py` | 16 | Passed / Review / Flagged rules, `GET /`, `GET /invoices`, the Excel export contents, Reset |
| `tests/test_api_errors.py` | 13 | Retry then success on 429 and 529, giving up after 3 retries, missing / invalid key / no permission, `/upload` stopping on key errors, busy files not recorded |
| `tests/test_upload.py` | 5 | Flags and remarks stored, duplicates within one upload and across uploads, one failed file not stopping the batch, a failed remark call keeping the flags |

The tests make no Claude API calls (the API is replaced by fakes), so they are free and
quick to run.

---

## 10. Limitations

- **AI extraction can make mistakes.** A blurred scan, a handwritten invoice or an unusual
  layout can be misread. Results can also differ slightly between runs, because the model
  is not deterministic. Every result needs auditor review.
- **The GSTIN check is offline.** It verifies the format and checksum only. It does not
  confirm on the GST portal that the GSTIN is registered, active, or belongs to the named vendor.
- **Invoice-level checks only.** Line items, HSN/SAC codes, GST rates, quantities, rates and
  reverse charge are not checked. Neither are e-invoice IRN/QR codes, matching against GSTR-2B,
  or matching against the books of account.
- **Heuristic warnings:** the Sunday-date and round-figure checks only point to items for
  review; they are not errors.
- **Duplicates** are matched on exact vendor GSTIN + invoice number (ignoring case and spaces).
  A re-typed number with a small variation would not be caught.
- **Total invoice value** includes Flagged invoices, duplicates among them.
- **Single user, local only:** there is no login, no audit trail of reviewer actions, and no
  multi-user access. The SQLite database is meant for a demo, not for a firm-wide deployment.
- **Speed and cost:** invoices are processed one after another (roughly 4–10 seconds each in testing)
  and each one uses the paid Claude API. An internet connection is needed.
- Supported file types: PDF, JPEG, PNG, GIF and WebP.

---

## 11. Data confidentiality

- **Synthetic data only.** All invoices, vendors, PANs and GSTINs in this project are fictional.
  No client data was used to build or test it.
- **API key stays local.** The key is read from `.env`, which is listed in `.gitignore`
  and is not part of this repository. `.env.example` contains only a placeholder.
- **Auditor review.** All AI output (extracted fields and remarks) is reviewed by the auditor
  before it is relied on. The Excel sheet has a *Reviewed by / Date* column for sign-off.
- **Real client documents** would leave the firm when sent to the Claude API. Before any such
  use, confirm the firm's data-handling policy, the engagement's confidentiality obligations
  under the ICAI Code of Ethics, and the AI provider's commercial and data-retention terms.
  Obtain any approvals needed, and keep databases and exports containing client data out of
  version control (`*.db` is already ignored).
