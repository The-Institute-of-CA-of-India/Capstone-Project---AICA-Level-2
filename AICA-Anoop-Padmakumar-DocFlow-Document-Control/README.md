# DocFlow: AI-assisted Document Control for Supplier Invoices

**AICA Level 2 Capstone Project** | Anoop Padmakumar, Chartered Accountant, Muscat, Oman

DocFlow controls the life of a supplier invoice (and related payment documents) from the day it reaches the
finance desk until it is paid: registration with a unique serial number and QR label, desk checks, GRN
matching, approval by amount, rejection and return, payment tracking, and a tamper-evident audit trail.
It was built with Claude (Anthropic) as an AI pair-programmer, from a finance professional's requirements;
the prompts used are in [`docs/PROMPTS.md`](docs/PROMPTS.md).

![Status board](docs/screenshots/02-status-board.png)

## The problem

In a contracting group, invoices travel on paper between stores, document control, division heads and
accounts. Typical failures: documents lost or sitting for weeks, nobody knowing where an invoice is,
invoices paid without a goods-receipt (GRN) match, one person both preparing and approving, and no proof of
who did what. DocFlow replaces the paper trail with a controlled workflow.

## What it does

| Area | Feature |
|---|---|
| Registration | Serial number, QR label, arrival checks, duplicate warning, master scan stored with a SHA-256 fingerprint |
| Controls | GRN scan compulsory at Stores; invoice vs GRN amount check; maker and checker must be different people |
| **Approval by amount** | Up to 500 OMR: Stores + Document control only. Above 500 up to 1,000: Division coordinator. Above 1,000: Division manager. **Limits are configurable** in the app |
| Exceptions | Return to an earlier person with a reason; reject and route to Procurement, Accounts, Division or Document control |
| Payment | Pending PDC / pending payment / already paid; cheque or bank-transfer reference and date |
| Visibility | "Where is it now" pipeline on every document, Status board, Ageing, Unpaid, History; each role sees only what it should |
| Audit | Append-only, hash-chained audit log with an integrity check screen |

Control practices reflected: segregation of duties (maker-checker), three-way match
(PO, GRN, invoice), delegation-of-authority limits, document retention.

## Run it

**Option 1: the Windows program (no Python needed).** Download `DocFlow.exe` from this Google Drive folder
https://drive.google.com/drive/folders/14MjcIa8-9MH194kJpYJVoky9dbVn-2Q9?usp=sharing
(click the file, then the download icon), put it in a normal folder such as `C:\DocFlow` and double-click it. A black window opens,
then your browser. Keep the black window open while you use the program. Sample users and documents are created
on the first start, in a `DocFlow_Data` folder next to the exe.

> Windows SmartScreen may warn because the program is not code-signed: click **More info**, then **Run anyway**.
> If you prefer not to trust a downloaded exe, build it yourself (see below) or run from source (Option 2).
> It works offline: everything runs on your own computer.

**Option 2: from source** (Python 3.11 or newer)

```
pip install -r requirements.txt
streamlit run app.py
```

Sign in with the *Demo mode* box on the login screen, or any sample user (`sample_data/sample_users.csv`).

## Build the EXE yourself (Windows)

1. Install Python 3.11+ (tick "Add Python to PATH").
2. Double-click `build_exe.bat` (5 to 10 minutes). The program appears in `dist\DocFlow.exe`.

`build_exe.sh` does the same on Linux or macOS. Data is stored in a `DocFlow_Data` folder next to the program.

## Repository map

| Path | Content |
|---|---|
| `app.py` | Streamlit screens |
| `docflow/` | Business logic: workflow engine, approval limits, reports, audit, storage |
| `DocFlow.exe` | Ready-to-run Windows program (built with `build_exe.bat`) |
| `launcher.py`, `build_exe.*` | Packaging into an EXE |
| `tests/` | 50 automated tests, including screen-level tests of the Streamlit app |
| `docs/` | Manual, demo script, prompts, test results, release notes, screenshots |
| `sample_data/` | Fictional PDFs and users for the demo |

## Release notes

See [`docs/RELEASE_NOTES.md`](docs/RELEASE_NOTES.md).

## Tests

`python -m pytest -q` runs the whole suite (results in [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md)).

## Limits of this version

Prototype for learning and demonstration: SQLite database, single computer, sample users share one password,
no e-mail sending. Do not use real company data without a security review.
