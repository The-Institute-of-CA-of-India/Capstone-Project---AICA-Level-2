Project Report – GSTR-3B Automation Tool
AICA Level 2 Capstone Project · CA Aakash Gupta
1. Background
A CA firm handles a monthly GST compliance assignment for an institutional client registered in 16 states (15 regular GSTINs + 1 ISD). Each branch sends its sales register, purchase/expense register, e-invoices and trial balance in its own format. The firm has to prepare a GSTR-3B working for each GSTIN, a consolidated working and a summary mail every month, within the due date (20th of the following month).
2. Objectives
Cut the monthly preparation time by automating import, mapping and computation.
Make the output consistent across GSTINs and months.
Keep the CA in control: nothing is guessed silently and nothing is filed automatically.
Keep client data and credentials confidential.
3. Approach
The tool was built through AI-assisted development (the "vibe-coding" approach taught in AICA Level 2):
Master prompt – a detailed specification written as a prompt: masters, import, mapping, sales/ITC reconciliation, Rule 42/43, Table 5, HSN, outputs.
Modular build – the AI agent built the system in modules (config, database, GST validators, import engine, mapping engine, calculation, Excel output, portal, GUI).
Single-file bundle – all modules are bundled into one runnable file, `gstr3b_app.py`, which installs its own libraries. Office staff do not need to set anything up.
Iterative refinement – 14 rounds of change requests from real use (see `DEVELOPMENT_LOG.md`).
Testing – built-in self-test for the core tax logic; real-data testing done by the CA on the office machine.
4. Architecture
```
            ┌──────────────────────────── PySide6 GUI ─────────────────────────────┐
            │ Dashboard │ Process 3B │ Review & Edit │ GSTR-1 │ Masters │ Portal │ … │
            └───────┬───────────┬──────────────┬─────────────┬──────────┬─────────┘
                    │           │              │             │          │
   Input files ─► Import engine ─► Mapping engine ─► GST calc ─► Excel writer ─► Working + Mail copy
  (xlsx/xls/csv/   (header detect,  (rules + learning,  (Rule 42/43,   (openpyxl)
   pdf/json)        fuzzy match)     exceptions list)   RCM, Table 5)
                    │                                        ▲
                    ▼                                        │
              SQLite database (local PC)          GST portal fetch (Selenium,
              masters, mappings, logs, locks      user types captcha)
                                                             │
                                       Credentials ◄── Windows Credential Manager (keyring)
                                       Gemini API  ◄── only words the summary mail
```
Layer	Technology
User interface	PySide6 (Qt) with qt-material theme
Data handling	pandas, numpy, Decimal arithmetic for tax
File reading	openpyxl, xlrd, csv, pdfplumber
Fuzzy matching	RapidFuzz
Database	SQLite through SQLAlchemy ORM
Browser automation	Selenium
Secrets	keyring (Windows Credential Manager)
AI	Google Gemini API (optional, mail wording only)
5. Key GST logic implemented
GSTIN validation – state code, PAN structure and the check digit.
HSN normalisation – ranges such as "88686 to 88717" are rejected, not guessed.
Rule 42 / 43 – common-credit reversal in the ratio of exempt to total turnover.
RCM – tax under reverse charge is payable in cash only; RCM is picked up from the previous month, then history, then TB RCM ledgers, then rent.
Table 5 – exempt, nil-rated and non-GST inward supplies.
GSTR-1 – B2B with an IRN comes from e-invoices; the user fills B2C, B2CL and Exempt; a tie-out row shows the difference.
Due date – 20th of the following month.
6. Controls and confidentiality
Risk	Control
Wrong auto-mapping	Mapping never guesses silently; unsure items go to an exceptions list
False comfort in checks	A check not performed shows "Not Available for Verification", never "Matched"
Password leak	Portal ID/password and API key stored only in Windows Credential Manager
Database corruption	Live database blocked from OneDrive; OneDrive used only for backups
Multi-user conflicts	Record locks and activity log for office LAN use
AI hallucinating figures	Gemini receives only the program-built points and words the mail; it does not compute anything
Automated filing risk	The tool prepares workings only; the captcha and filing stay with the user
7. Results
One click produces the consolidated GSTR-3B working and its mail copy for all GSTINs.
Client file layouts are learnt once and reused every month.
Cash and credit ledger balances are read from the portal instead of typed by hand.
Built-in self-test: all checks passed.
8. Learnings
A clear, detailed prompt is the most important input when building software with AI.
Domain knowledge (GST law, CA review practice) decides the quality of the tool, and AI handles most of the code.
Building in small, testable rounds and giving precise feedback (with screenshots) works much better than asking for everything at once.
Confidentiality must be designed in from the start: local data, secrets in the OS vault, and AI kept away from the numbers.
9. Future scope
GSTR-2B vs purchase register reconciliation.
GSTR-9 annual return working from the monthly data.
A Tally MCP connection (as covered in AICA L2 Module 10) to pull ledgers directly instead of exporting files.
