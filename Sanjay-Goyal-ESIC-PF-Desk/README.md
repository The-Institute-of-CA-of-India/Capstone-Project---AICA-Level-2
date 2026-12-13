# ESIC & PF Desk: matching portal downloads with the books of account

**AICA Level 2 Capstone Project**
Submitted by: CA Sanjay Goyal | ICAI Membership No.: 095684 | AICA Level 2 Batch: AICA-L2B117
Demo video: https://youtu.be/SbUxhxkRBZw

> All data in this folder is **dummy data** for a fictional company, *Sunrise Textiles Private Limited*. No real employer, employee, IP number, UAN, establishment code or Tally data is included. The tool never asks for or stores portal passwords.

## The problem

In a statutory audit or a tax audit, the auditor has to confirm that the PF and ESIC contributions shown in the books were actually computed correctly, filed, and paid on time. Today this is done by hand:

- ESIC and EPFO portals give separate PDFs (contribution history, ECR return statement, challan, payment receipt) for every month.
- The books (Tally Prime or Zoho Books) show provisions and payments in the PF and ESIC ledgers.
- Someone has to read each PDF, check rates and wage ceilings, compare challans to bank entries, and find late payments (interest 7Q, damages 14B).

For one client this takes hours per month. For a practice with many clients it does not scale.

## What the tool does

`ESIC-PF-Desk.html` is a single page that runs in Chrome or Edge on the auditor's own computer. The data stays in the browser.

| Tab | What it does |
|---|---|
| Portal & upload | Opens the ESIC and EPFO login pages (the user signs in on the portal). Turns a salary sheet into the ESIC monthly-contribution upload file and the PF ECR text file, and flags problems before filing. |
| Import downloads | Reads ESIC contribution history (PDF/Excel), ESIC challans, EPFO ECR/return statements (PDF), ECR text files and EPFO payment confirmation receipts. |
| ESIC analysis | IP-wise wages, employee share paid against the share due at 0.75%, employer share at 3.25%, wage ceiling, joiners/leavers, payment date against the due date. |
| PF analysis | UAN-wise EPF/EPS/EDLI wages and shares, name check against the UAN record, challan accounts 1, 2, 10, 21, 22 against the payment receipt, 7Q interest and 14B damages, delay in upload and payment. |
| Match with books | Imports PF and ESIC ledgers from Tally Prime or Zoho Books (Excel/CSV), or reads them live from TallyPrime. Matches each challan to the book payment by TRRN/challan number, then by amount and date. Compares month-wise provision and payment with the portal and lists book payments that have no challan. |
| Settings & data | Rates and ceilings can be changed. Data can be backed up as JSON. |

Every analysis can be exported to Excel (`sample_output/` has examples).

## How to run

1. Download or clone this folder.
2. Open `ESIC-PF-Desk.html` in Chrome or Edge. Internet is needed once per session, because the PDF and Excel reader libraries (pdf.js and SheetJS) load from a CDN.
3. **Import downloads**: select all files from `sample_data/02_ESIC_Portal_Downloads` and `sample_data/03_EPFO_Portal_Downloads`.
4. **Match with books**: choose *Import ledger* and select both files in `sample_data/04_Books_of_Account_Tally_Exports`.
5. Open the ESIC analysis, PF analysis and Match with books tabs.
6. Optional: on **Portal & upload**, load `sample_data/01_Salary_Registers/Salary_Register_Jan_2026.xlsx` to see the upload-file generator.

### Optional: read ledgers live from TallyPrime

Run `Start ESIC-PF Desk with Tally.bat` (needs Node.js). It starts `tally-bridge.js`, which serves the page at `http://127.0.0.1:9100` and forwards **read-only** export requests to TallyPrime on port 9000. Requests that would import, create, alter or delete data are refused. In TallyPrime: F1 → Settings → Connectivity → Client/Server configuration → TallyPrime acts as *Both*, Enable ODBC *Yes*, Port *9000*.

## The sample data

Fictional establishment: Sunrise Textiles Private Limited (ESIC code `99000123450001001`, PF establishment `DLNDL9999999000`). 10 employees, three wage months (Jan, Feb, Mar 2026). The data deliberately contains issues, so the tool has something to find:

| Where | What the tool should show |
|---|---|
| ESIC, Feb 2026 | Challan paid on 20-Mar-2026, 5 days after the due date. |
| PF, Feb 2026 | In the ECR, employee "FARHANA KHAN" differs from the UAN record "FARHANA KHAN S". |
| PF, Mar 2026 | ECR uploaded 5 days late (20-Apr) and paid 7 days late (22-Apr). The receipt carries 7Q interest of ₹60 and 14B damages of ₹25. |
| PF, all months | Three employees sit at the ₹15,000 EPF wage ceiling (the tool notes that EPF wages are capped). Two employees earn above ₹21,000 and have no ESIC number. One joiner (Jan, 20 days) and one leaver (no pay in Mar). |
| Books, ESIC Feb | Book payment is ₹150 less than the challan (5,137 against 5,287). |
| Books, ESIC Mar | Challan of ₹4,743 has no payment entry in the books. |
| Books, ESIC Dec 2025 | A payment of ₹1,450 in the books has no challan on the portal side. |
| Books, PF Mar | Provision is ₹133 lower than the portal amount (₹48 short, plus ₹85 interest and damages not provided). |

Totals per month (portal): ESIC ₹5,278 / ₹5,287 / ₹4,743; PF ₹29,408 / ₹29,444 / ₹27,323.

The PDFs in `sample_data` were generated for this project to follow the layout of the portal downloads. They are not real portal documents. `sample_data/05_Alternate_Formats` shows the Excel and ECR text routes.

## Where it helps in an audit

- **Tax audit**: Form 3CD clause 20(b), disallowance under section 36(1)(va) for employee contributions deposited after the due date, and section 43B.
- **Statutory audit**: CARO 2020 clause (vii)(a), undisputed statutory dues (provident fund, employees' state insurance) and delay in depositing them.
- **Working papers**: the exported Excel files can be attached to the audit file as evidence.

## Folder contents

```
ESIC-PF-Desk.html                 The application (single file)
tally-bridge.js                   Local read-only bridge to TallyPrime
Start ESIC-PF Desk with Tally.bat Launcher for the bridge
sample_data/                      Dummy salary registers, portal downloads, Tally ledger exports
sample_output/                    Excel reports produced from the sample data
docs/screenshots/                 Screens of each tab with the sample data
```

## Limits and honest notes

- The PDF readers are built for the common layout of the ESIC and EPFO downloads. If the portals change their format, the reader may need an update, and the Excel/ECR text routes remain available.
- The tool reviews and matches. It does not file returns or pay challans.
- Rates, ceilings and due dates are editable in Settings. Check them against current law before relying on any result.
- Live ledger reading was tested against TallyPrime only. For Zoho Books, use the Excel export.
- No passwords, API keys or tokens are stored in this folder or in the application.

## Disclaimer

This is a capstone prototype built with AI assistance. It supports, and does not replace, the professional judgement of the auditor.
