# GSTR-3B Automation Tool for CA Firms

**AICA Level 2 – Capstone Project**
**Participant:** CA Aakash Gupta
**Project type:** AI-assisted Python desktop application (Windows)

> A Windows desktop app that turns a client's raw sales registers, purchase/ITC registers, e-invoices and trial balance into a reviewed, CA-ready **GSTR-3B working** (plus GSTR-1 support) – for a client with many GSTINs across many states.
> It prepares a **working for CA review**. It does **not** file returns.

📹 **Demo video:** https://docs.google.com/videos/d/13kUyScJOzUQq5y5dFSJZ6spiXpih2f-34OAutZDj8Z4/edit?usp=drive_link

---

## 1. The problem

A multi-state client with **16 GSTINs** sends monthly data in different formats from every branch – Excel, CSV, PDF trial balances, e-invoice PDFs/JSON. Preparing GSTR-3B by hand means, every month, for every GSTIN:

- re-mapping column headers that change from branch to branch,
- classifying each ledger (taxable / exempt / non-GST, eligible / common / blocked ITC),
- working out Rule 42/43 common-credit reversal, RCM liability and Table 5 values,
- checking the cash and credit ledger balances on the GST portal,
- and writing the working plus a summary mail to the client.

It is slow, repetitive and error-prone.

## 2. The solution

A single-file Python desktop app (`gstr3b_app.py`, about 15,800 lines) that:

| Area | What it does |
|---|---|
| **Masters** | Client → GSTIN → Centre masters with GSTIN check-digit and PAN validation, HSN master, tax rates |
| **Smart import** | Reads Excel (.xlsx/.xls), CSV and PDF. Detects the header row, fuzzy-matches column names (RapidFuzz) and **learns each client's layout** so the next month imports with no input |
| **Trial balance** | Reads TB from PDF (column clustering) or Excel |
| **E-invoices** | Bulk upload of e-invoice PDFs (including merged multi-invoice PDFs), Excel, CSV, JSON with auto mapping; IRN column carried into Sales |
| **Ledger mapping** | Rule-based mapping with learning; it **never guesses silently**. Unsure items go to an exceptions list for the CA |
| **GST computation** | Taxable / exempt / nil / non-GST split, ITC classification, **Rule 42/43 reversal**, **RCM** (cash only), Table 5, HSN summary |
| **Review & Edit** | Excel-style column filters, bulk HSN entry, corrections log |
| **GST portal fetch** | Opens the portal in a browser (Selenium), fills the saved ID/password, **waits for the user to type the captcha**, then reads the Cash and Credit ledger balances and logs out |
| **Outputs** | One consolidated GSTR-3B Excel working + a mail-ready copy; GSTR-1 (B2C, B2CL, Exempt; B2B taken from e-invoices) |
| **AI (Gemini)** | Optional: Gemini only *words* the client mail. The figures and points are built by the program, never by the AI |
| **Safety** | Activity log, record locks for multi-user office LAN use, Errors tab with a stall watchdog |

### Design principles (CA-grade)
- **No silent guessing** – a check that was not done shows *"Not Available for Verification"*, never *"Matched"*.
- **No secrets in code** – GST portal passwords and the Gemini API key are stored in **Windows Credential Manager** (`keyring`), never in the code, database, outputs or logs.
- **Data safety** – the live SQLite database is kept on the local PC and is blocked from OneDrive folders (OneDrive is allowed for backups only).
- **Human in the loop** – the captcha is typed by the user; the tool never files a return.

## 3. AICA Level 2 learnings applied

| AICA L2 module | How it is used in this project |
|---|---|
| Module 1 – AI Agents & prompt engineering | A detailed "master development prompt" defined the full system; built step by step with an AI coding agent |
| Module 2 – Claude, connectors, agentic workspaces | Developed with Claude working directly on the project folder on the office PC; data-confidentiality rules applied throughout |
| Module 3 – Google AI Studio | Gemini API (key from AI Studio) used to draft the client summary mail |
| Module 5 – Offline use & privacy | All client data stays on the local machine; the AI never sees the figures |
| Module 6 – Python for CAs | Full desktop application in Python (PySide6, pandas, SQLAlchemy, openpyxl) |
| Module 9 – Workflow automation | End-to-end monthly workflow: import → map → compute → review → Excel output → mail, plus browser automation of the GST portal |

## 4. How to run

**Requirements:** Windows 10/11, Python 3.10 or later (see Annexure F of the course material), internet on the first run only.

```bash
# 1. Download this folder, then open Command Prompt inside it
# 2. (optional) install libraries yourself
python -m pip install -r requirements.txt

# 3. Run the app (it installs any missing libraries automatically on the first run)
python gstr3b_app.py
```

Other options:

```bash
python gstr3b_app.py --self-test          # run built-in checks and exit
python gstr3b_app.py --no-install         # do not auto-install libraries
python gstr3b_app.py --data-dir D:\GSTData  # choose where the local database is kept
```

On the first run the app loads a **demo client with 16 dummy GSTINs**, so you can explore every tab straight away.

### Self-test output

```
PASS  GSTIN check digit (Maharashtra sample)
PASS  HSN range is rejected, not guessed
PASS  Rule 42 ratio = 50%
PASS  Common ITC reversed at 50%
PASS  RCM tax is payable in cash only
PASS  Database created and sample master loads
PASS  Not-available check is never 'Matched'

ALL CHECKS PASSED
```

## 5. App screens (tabs)

`Dashboard` · `Process GSTR-3B` · `Review & Edit` · `GSTR-1` · `Masters` · `GST Portal Login` · `Errors` · `Help`

_Screenshots: add them to a `screenshots/` folder and link them here._

## 6. Folder contents

```
Aakash-Gupta-GSTR3B-Automation-Tool/
├── README.md               ← this file
├── gstr3b_app.py           ← the complete application (single file)
├── requirements.txt        ← Python libraries
└── docs/
    ├── PROJECT_REPORT.md   ← problem, approach, architecture, results, learnings
    └── DEVELOPMENT_LOG.md  ← how the tool was built with AI, request by request
```

## 7. Confidentiality note

This public copy contains **no client data**. The client name, GSTINs (PAN `ABCDE1234F`) and centres in the sample master are **dummy values**. No passwords, API keys or tokens are included.

## 8. Limitations

- GST portal screens can change; if a page is not recognised, the Process log names the saved page-text file for diagnosis.
- E-invoice PDF reading is heuristic; outputs must be reviewed by a CA.
- The portal "as on date" balance includes challans paid during the current month.

## 9. Disclaimer

Built for learning under the ICAI AICA Level 2 course. Outputs are workings for professional review, not filed returns. Third-party libraries and AI services are used as per their own licences and terms.
