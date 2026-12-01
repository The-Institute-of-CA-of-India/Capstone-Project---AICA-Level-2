# Financial Statements Generator – AICA Level 2 Capstone Project

**Submitted by:** CA Gibu Chacko (Membership No. 214280)

## Overview

A Windows tool that converts a general ledger / journal or a trial balance (Excel or CSV) into a formula-driven Excel workbook of financial statements
(position, performance, equity, cash flows, policies and notes, with supporting schedules and checks), and produces a matching Word report. It runs locally and offline.

The ready-to-run Windows program is file 1 (`FinancialStatementGenerator.exe`); the user manual is file 2; a recorded walkthrough is linked below.
The Python source of the program is in the `source/` subfolder (`financial_statement_generator.py`).

**Quick start (no Python needed):** download file 1 and double-click it. Windows SmartScreen or an antivirus may warn about an unsigned program - see section 1 below.
Detailed usage instructions follow after the contents table.

## Project video

Walkthrough of the project: <https://youtu.be/LELUG_UjknA>

## Contents of this folder

Numbers 1 to 6 match the prefixes on the file names in this folder. `README.md` carries no number so that GitHub displays it automatically.

| No. | Item | Description |
|-----|------|-------------|
| 1 | FinancialStatementGenerator (Windows application, `.exe`) | The financial statements generator - double-click to run |
| 2 | Financial Statement Generator User Manual (Word) | Step-by-step user manual |
| 3 | Sample_Journal_Apr_to_Jun_2026 - input (Excel) | Sample journal / ledger for April to June 2026 (input) |
| 4 | Sample_TB_31_March_2026 - input (Excel) | Sample trial balance at 31 March 2026 (input) |
| 5 | Output in Excel (Excel) | Generated financial statements workbook (output) |
| 6 | Output in word document (Word) | Generated Word report (output) |
| - | Capstone presentation (YouTube video, link above) | Recorded capstone presentation and walkthrough of the project |
| - | source/financial_statement_generator.py | Python source of the program (optional - see section 1a) |
| - | README.md | This file |

The program is supplied as a compiled Windows application (file 1) and as Python source in the `source/` subfolder. The script used to build the `.exe` is not included.

## Data declaration

All data used in this project (sample journal, sample trial balance and the outputs generated from them) is dummy / illustrative.
No client information is included.

---

# Financial statement generator - Windows use

Converts a general ledger / journal or a trial balance (Excel or CSV) into a **formula-driven** Excel workbook:
Position, Performance, Equity, Cash flows, Policies, Notes, then supporting sheets (Trial balance, Journal / Source TB,
Mapping, Inputs, Registers, Coverage, Exceptions, Checks, Preparer guide). Runs locally and offline.

## 1. Start the program

1. Download file 1 (`FinancialStatementGenerator.exe`, about 19 MB) to a local folder on your PC, e.g. `C:\FSGen`.
2. **Double-click it** to open the window (no console). The first start takes a few seconds while the program unpacks. No Python installation is needed.
3. Windows SmartScreen or an antivirus may warn about an unsigned program - choose *More info > Run anyway* or have IT whitelist it. The program needs nothing else on the PC.

The program contains its own calculation engine that evaluates every formula in the workbook, so **neither Excel nor LibreOffice is needed** to run the checks or create the Word report.

## 1a. Run from the Python source (optional)

Use this only if you prefer not to run the `.exe`.

1. Install Python 3.9 or later from <https://www.python.org/downloads/>. In the installer tick **Add python.exe to PATH**
   and keep **tcl/tk and IDLE** selected (this provides the file-selection window).
2. Open **Command Prompt** in the `source` folder (which contains `financial_statement_generator.py`) and run:

```bat
py -m pip install openpyxl python-docx
py financial_statement_generator.py
```

`openpyxl` writes the workbook and `python-docx` writes the Word report; everything else is in the Python standard library.

Command-line alternative (no window):

```bat
py financial_statement_generator.py --input ledger.xlsx --sheet "Raw data" --entity "My Trading LLC" ^
   --legal-form "Limited liability company (LLC)" --period-type Interim --start 2026-01-01 --end 2026-03-31 ^
   --commenced --commencement-date 2026-01-01 --out-dir C:\FSGen\out
py financial_statement_generator.py --help
```

To refresh the Word report from a saved workbook:

```bat
py financial_statement_generator.py --word-from-workbook "C:\FSGen\out\My_FS.xlsx"
```

## 2. Run

When the window opens, choose:

| Section | What to do |
|---|---|
| 1. Input data | Browse to the ledger / journal or trial-balance file, pick the worksheet, say whether it is a journal or a trial balance, and (for a trial balance) whether it is **period-movement** or **closing**. |
| 2. Entity and period | Entity name, legal form (drives equity wording), framework (IFRS annual / IAS 34 interim / management accounts), period type, period start, reporting date, financial-year start. Dates are `YYYY-MM-DD`. |
| 3. Opening balances | Supply an opening trial balance **or** tick "entity commenced during this period" (only if true). Nothing is assumed. |
| 4. Comparatives | Optional prior-period trial balances. Missing comparatives show as **Not provided** - never as zero. |
| 5. Template | Optional: a policies/notes template workbook whose headings feed the *Coverage* sheet. |
| 6. Output | Output folder (a **local** folder such as `C:\FSGen\out` is the most reliable; OneDrive folders can lock files while syncing), tick **Create Word report** (default), optional banner text. A **new** file is always created (`_v2`, `_v3` ... if the name exists); source files are only read. |

## 3. Input formats understood

* **Journal / GL**: columns for date, reference, narrative, *either* Debit + Credit *or* one signed Amount (choose the sign convention),
  optional account code, account name and entry type (`Opening`). Excel serial dates, text dates (day-first) and amounts such as
  `1,234.500`, `(1,234.500)` are read. If the file has **no account information** (as in the sample), accounts are classified from the
  narrative by visible rules and shown as blue input cells in the *Journal* sheet for you to approve or correct.
* **Trial balance**: account code and/or name with Debit/Credit columns, or one signed balance column; optional Opening / Movement /
  Closing column sets. A closing TB alone cannot produce cash flows; a post-closing TB cannot reveal profit - the program says what is needed.

## 4. After generation

1. Open the workbook; if Excel opens it in **Protected View**, click **Enable Editing** so formulas calculate. (The `_values_cached` copy
   contains calculated values for viewers that do not calculate.)
2. Review **Exceptions**, then **Mapping** (set *Approved = Y*), then complete **Inputs** (blank = missing, typed `0` = confirmed nil).
3. Clear every INCOMPLETE and FAIL line on **Checks**. Statements carry a provisional marker (¹) until tax, ECL and NRV assessments are resolved.
4. Post any adjustments in the ledger and re-run.

## 4a. If you see "Permission denied"

The program writes the workbook once and then does all checking and Word creation on a private temporary copy, so it no longer reopens the saved file. If a copy
cannot be made (the file is open in Excel, or OneDrive is syncing it) the Excel workbook is still delivered and the screen explains what to do: close the file, pause
OneDrive or choose a local output folder, and run again (or use the **Word report from a saved workbook...** button).

## 5. Word report

Every run writes `<name>.docx` next to `<name>.xlsx` (untick **Create Word report** to skip). It contains a cover with the checks status, the four primary
statements, notes 1-5 (policies), the supporting notes, **Appendix A - Tax working** and **Appendix B - Checks and outstanding items**.
It is a transcription of the calculated workbook, so Word and Excel cannot disagree. For a PDF, open the `.docx` in Word and choose File > Save as PDF.

After you complete *Inputs* and *Tax working* in Excel and save, refresh the Word report with the **Word report from a saved workbook...** button in the window
(the program uses the values saved by Excel, or calculates them itself).

## 6. Tax and deferred tax working

The **Tax working** sheet (after *Notes*) computes, from your inputs only: current tax (taxable-profit method for annual statements; estimated average annual
effective rate for IAS 34 interim statements), deferred tax on temporary differences (property and equipment, inventories, receivables, end-of-service benefits,
other provisions, tax losses) with a recognition test for deferred tax assets, and the IAS 12.81(c) rate reconciliation. **No rate, tax depreciation or tax base
is defaulted**: a blank input shows *Outstanding* and keeps the tax lines provisional; a typed 0 is a confirmed nil. On *Inputs*, **Tax amounts source** chooses
between the Tax working (default) and manual entry. The working recognises only the amount *not yet recorded in the ledger*, so tax already posted is not duplicated.

## 7. Limits you should know about

* A balancing workbook is not evidence of IFRS compliance; the compliance statement is withheld until you confirm it.
* Tax is never computed from a default rate; enter assessed current / deferred tax on **Inputs**.
* The standards register in note 3 is a starting list (compiled 2026-11-25); verify it on ifrs.org and edit the assessments on *Inputs*.
* Statutory references (Income Tax Law RD 28/2009 as amended; VAT Law RD 121/2020) are pointers - verify the current text on the Oman Tax Authority portal.

## 8. Second quarter with the 31 March trial balance as opening position and comparative

Inputs: the **second-quarter ledger** (1 April to 30 June) and the **trial balance at 31 March** (closing basis, income and expense accounts still open, i.e. before any year-end closing).
These correspond to sample files 3 and 4 in this folder.

1. **Input data:** the Q2 ledger; input type *General ledger / journal*.
2. **Entity and period:** period start `2026-04-01`, reporting date `2026-06-30`, **financial year start `2026-01-01`**.
3. **Opening balances:** browse to the 31 March trial balance and enter its date `2026-03-31`. Do *not* tick "commenced during this period". Its balance-sheet accounts become the opening position and its
   income and expense accounts become the profit brought forward in equity.
4. **Comparatives:** comparative period start `2026-01-01`, end `2026-03-31`, comparative file **blank**: the same trial balance supplies the January to March profit or loss
   (and the 31 March position when *Comparative position date* is `2026-03-31`). If the entity started on 1 January enter that as the commencement date: the comparative quarter then opens from nil.
5. **Account names:** when the ledger has no account codes, trial-balance accounts are matched to the ledger by **name** (for example "Bank", "Trade payables"), so use the same names in both files.

If instead one ledger covers both quarters (1 January to 30 June), leave the opening trial balance empty and the comparative file blank: entries before 1 April become the opening balances and the same ledger supplies the comparative quarter.

The comparative columns show profit or loss, changes in equity and cash flows for January to March. IAS 34.20 asks for the comparable period of the *preceding year* and year-to-date figures; comparing with the preceding quarter
is a management-reporting presentation, and the *Exceptions* sheet says so.
