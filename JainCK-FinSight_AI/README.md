# FinSight AI | AICA Level 2 Capstone

**CA Jain C.K. | ICAI Membership No. 204174 | AICA-L2-B131**
Version 0.3.4, 23 December 2026. Python application with Claude connected through an n8n webhook.

FinSight AI turns monthly ERP extracts into controlled management reports: budget against actual, receivables, payables, inventory and operating working capital. Python does every calculation. Claude, if switched on, only interprets authorised totals.

## 1. Start

1. Extract the ZIP to a folder on this computer.
2. Install 64-bit Python 3.12, 3.13 or 3.14 from https://www.python.org/downloads/ if it is not present. Tick **Add python.exe to PATH**.
3. Double-click `02_Code\Start_FinSight_AI.bat`. The first start installs every library automatically from the package and can take a minute. The browser then opens http://127.0.0.1:8765.
4. Choose an empty work folder outside this package, for example `C:\FinSightAI_Demo_Work`, and create the administrator password. Avoid OneDrive or Dropbox folders.

Keep the black command window open while you work. Press Ctrl+C in it to stop.

Use a new work folder. Do not open a version 0.2 work folder with this version.

## 2. Load the fictional data

In **Data Management**, upload each file in this order. Enter the control total where one is given.

| Order | File in 04_Synthetic_Examples | Upload type | Control total |
|---|---|---|---|
| 1 | 01_Master.xlsx | Master workbook | |
| 2 | 02_Budget_2026.xlsx | Annual budget | 372,960 |
| 3 | 03_Actuals_2026-11-30.xlsx | Cumulative actuals | 309,750 |
| 4 | 04_Actuals_2026-12-20.xlsx | Cumulative actuals | 340,830 |
| 5 | 05_Receivables_2026-12-20.xlsx | Accounts receivable | 80,000 |
| 6 | 06_Payables_2026-12-20.xlsx | Accounts payable | (34,500) |
| 7 | 07_Inventory_2026-12-20.xlsx | Inventory | 63,000 |
| 8 | 08_Prior_Year_Actuals_2025-12-20.xlsx | Cumulative actuals | 307,692 |

`09_Faulty_Actuals_DO_NOT_PUBLISH.xlsx` contains deliberate errors. Upload it to show that FinSight refuses it.

Two warnings are intentional: the payables file has two Delay columns and only the first is used, and one receivable has no due date.

**Expected results** for company DEMO at 20/12/2026, all divisions, in QAR:

| Measure | Amount |
|---|---|
| Annual and year-to-date budget profit | 372,960 |
| Actual profit to date | 340,830 |
| Variance (Budget minus Actual), full-month budget | 32,130 adverse |
| Variance counting 20 of 31 days of December (estimate) | 21,102 adverse |
| December movement | 31,080 |
| Net receivables | 80,000 |
| Net payables | (34,500) |
| Inventory | 63,000 |
| Operating working capital | 108,500 |
| Sales growth | 11.11% |

## 3. Connect Claude

Follow `05_Workflow\Setup_n8n_Claude.md`, then start with `Start_FinSight_with_Claude.bat`. Without it, FinSight gives rule-based insights and makes no AI call. In both cases the management brief opens in a popup window with the headline figures, and can be exported to Excel.

## 4. Before using company data

This is a single-computer prototype. Company use needs data and AI approval, reconciliation to real ledgers, IT-managed sign-in, HTTPS, encrypted storage, a multi-user database and independent security testing. Mark the workspace **PRODUCTION** in Administration before loading company data, so that reset is locked. Never put a real workspace, API key or token in the submission ZIP.

## 5. Contents

| Folder | Contents |
|---|---|
| 01_Project | Project summary and change record |
| 02_Code | Application, start files and bundled libraries |
| 03_Prompts | Development brief, Claude addendum and runtime prompt |
| 04_Synthetic_Examples | Fictional Excel files |
| 05_Workflow | n8n workflow for Claude and setup guide |
| 06_Testing | Automated tests and results |
| 07_Demonstration | Presentation with speaker notes, recording checklist and screenshots |

Submission rules, deadline and form: check your batch B131 instructions and the [ICAI Level 2 guide, Ver 8.0](https://ai.icai.org/assets/upload/attachment/AICA_L2.pdf), page 6 and Annexure D.
