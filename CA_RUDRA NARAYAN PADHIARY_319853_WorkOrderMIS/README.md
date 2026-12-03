# Work Order / Service Order MIS Dashboard

**AICA Level 2 — Capstone Project**
Participant: [Your Name] · Membership No.: [Membership No.] · Batch: [Batch]

An AI-assisted management information system for contractors who execute work orders /
service orders for clients (mining, material handling, equipment hiring, plant services).
It replaces scattered Excel registers with one dashboard for work orders, daily production
and certification, diesel, equipment and manpower registers, monthly targets, penalty
monitoring, alerts and ready-to-send Excel / PDF / CSV reports.

> All data in this repository is **fictitious demo data**. No client, employee or
> confidential information is included.

## What it does

| Area | Features |
|---|---|
| Work Order Master | Work orders with several UOM items (Sl. No. 1, 2, 3 …), rate × quantity value, management target vs contractual minimum, client picker, **PDF attachment of the work order** |
| **AI: penalty clause reader** | When the work order PDF is uploaded, the app extracts its text and asks an AI model (Claude) for a short summary of penalties, liquidated damages and targets, filling *Penalty clause / terms* for the user to check |
| Daily Entry | Production & certification by shift (A / B / C / General) and Sl. No.; diesel issued by equipment with status; employee-wise manpower with attendance and OT categories (Normal OT, P+1 … P+8) |
| Carry-forward | Equipment and manpower lists carry forward to the next day automatically; litres, attendance and OT are entered fresh each day |
| Monitoring | 14-KPI dashboard, monthly target vs minimum vs actual, pending certification, shortfall, penalty exposure, alerts & exceptions |
| Reports | 14 reports, consolidated MIS, Excel (formatted, frozen headers), PDF (A4/A3, page numbers) and CSV, written in plain JavaScript with no external libraries |
| Control | User IDs and passwords (PBKDF2), roles, user-wise work order and screen access, audit trail of every change, backup / restore |
| Usability | Linked type-to-search filters, Excel-style column filters, desktop install, works on phone / tablet |

## How to run (Windows)

1. Download this folder.
2. Double-click **START_MIS.bat**.
3. Choose **2 – Open with demo data**. The demo signs in as **demo / Demo1234**.
4. Choose **3** to run the 60 automated checks (a green panel means all passed).

Without Windows: open `app/demo.html` in Chrome or Edge.

## Folder contents

```
app/            the application (HTML, CSS, JavaScript — no external libraries)
tests/          60 automated checks, demo data loader, end-to-end test
tools/          small local web server for Windows
docs/           Project_Report.pdf, Video_Script.md
screenshots/    screens of the demo version
START_MIS.bat   one-click launcher
```

## Technology

HTML5, CSS3, JavaScript (ES2020) · browser storage / hosted database · Web Crypto (PBKDF2)
· custom XLSX and PDF writers · SVG charts · Claude (generative AI) for building the
application and for reading penalty clauses from work order PDFs · Playwright for testing.

## How AI was used

1. **Building with AI** — the whole application was specified in plain English and built,
   changed and tested step by step with an AI assistant (Claude), from the first phase to
   60 automated checks.
2. **AI inside the application** — the penalty-clause reader summarises the contract terms
   of an uploaded work order. The user always reviews the text before saving.
3. **Responsible use** — only demo data in this submission; the AI summary is a draft for a
   human to check; nothing is saved without the user's action.

## Declaration

I declare that this project is my original work, prepared for the AICA Level 2 Certificate
Course. I agree that on submission it becomes the property of ICAI, and I consent to ICAI and
AI in ICAI publishing it in whole or in part for knowledge sharing.

[Your Name], [Membership No.]
