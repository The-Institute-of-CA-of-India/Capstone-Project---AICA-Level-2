# GST Return Filing Tracker

**Track the GST return filing of all your clients in one place — monthly, quarterly (QRMP) and composition dealers — with filing dates read from the GST portal and alerts for returns that are near the due date and still not filed.**

Capstone project — **ICAI AI Training (Level 2)**
Author: **CA Vipin Jain** (FCA, LLB), V. Rawal & Co., Chartered Accountants, New Delhi

![Return Grid](docs/screenshots/2_return_grid.png)

---

## The problem

A CA firm files GST returns for many clients. Every month someone has to find out, client by client:

- Is this client a **monthly** filer, a **quarterly (QRMP)** filer or a **composition** dealer?
- Has **GSTR-1 / GSTR-3B** (or **CMP-08 / GSTR-4**) been filed for each period — and **on which date**?
- Which returns are **close to the due date and still not filed**, and which are already **overdue**?

Doing this by hand on the GST portal means a separate search, captcha and note for every client, every month. Returns slip through, and late fee and interest follow.

## The solution

A desktop application (Python) and a Chrome extension that:

| | |
|---|---|
| **Segregates clients** | Monthly filers, Quarterly (QRMP) filers, Composition dealers — read automatically from the portal |
| **Tracks every return** | GSTR-1 and GSTR-3B for every month/quarter; CMP-08 every quarter and GSTR-4 every year for composition dealers |
| **Shows the date of filing** | Each filed cell shows the date; late filings are marked |
| **Highlights risk** | Red = overdue and not filed · Amber = due within *n* days · Orange = past due, not yet checked |
| **Reads the GST portal** | Public *Search Taxpayer* page: the program fills the GSTIN, you type only the captcha and press Enter; it reads name, location, GSTIN status, return type and filing dates for every financial year from 2017-18 |
| **Knows the law** | Built-in due dates (incl. 22nd/24th QRMP state groups), notified extensions, 3-year time limit, sequential-filing rule |
| **Reports** | Colour-coded Excel report (status grid, composition sheet, action list, client master) |

## Screenshots

| Dashboard | Clients |
|---|---|
| ![Dashboard](docs/screenshots/1_dashboard.png) | ![Clients](docs/screenshots/3_clients.png) |
| **Portal Check** | **Settings** |
| ![Portal Check](docs/screenshots/4_portal_check.png) | ![Settings](docs/screenshots/5_settings.png) |

*All screenshots use dummy GSTINs and names.*

---

## Quick start (Windows)

1. Download this repository (**Code → Download ZIP**) and unzip it.
2. Open the `desktop-app` folder and double-click **`Run_GST_Tracker.bat`**.
   - If Python is not installed, the launcher installs it (one time) and asks you to run it again.
   - The first start installs the required libraries (PyQt5, openpyxl, Playwright) automatically.
3. Go to **Clients → Add / paste clients** and paste GSTINs from Excel
   (`GSTIN | Name | Monthly/Quarterly/Composition | Staff` — only the GSTIN is required).
   A sample file is in [`sample-data/sample_clients.csv`](sample-data/sample_clients.csv).
4. Go to **Portal Check → Start**. For each client the browser shows the GSTIN already filled in:
   **type the captcha and press Enter**. The program does the rest and moves to the next client.

Alternative: install Python from python.org (tick *Add python.exe to PATH*), then
`pip install -r desktop-app/requirements.txt` and `python desktop-app/GST_Return_Tracker.py`.

### Chrome extension

The `chrome-extension` folder is the browser version (GST Practice Helper):
`chrome://extensions` → turn on **Developer mode** → **Load unpacked** → select the `chrome-extension` folder.
See [`chrome-extension/README_extension.md`](chrome-extension/README_extension.md).

---

## How it works

```mermaid
flowchart LR
    A[Client list<br/>paste / Excel import] --> B[(Local data file<br/>gst_tracker_data.json)]
    P[GST portal<br/>Search Taxpayer] -- "GSTIN filled in,<br/>user types captcha" --> R[Portal reader<br/>Playwright + page scripts]
    R -- "profile, return type,<br/>filing dates per FY" --> B
    B --> E[Compliance engine<br/>due dates · status · rules]
    E --> D[Dashboard &<br/>action list]
    E --> G[Return grid<br/>colour-coded]
    E --> X[Excel report]
```

**Compliance engine — key rules built in**

| Return | Filer type | Due date used |
|---|---|---|
| GSTR-1 | Monthly | 11th of the following month |
| GSTR-1 | QRMP | 13th of the month after the quarter |
| GSTR-3B | Monthly | 20th of the following month |
| GSTR-3B | QRMP | 22nd or 24th after the quarter, by State of principal place of business |
| CMP-08 | Composition | 18th of the month after the quarter |
| GSTR-4 | Composition | 30 June after the financial year (30 April up to FY 2023-24) |

- **Notified extensions** can be added in Settings (e.g. N/N 01/2026-CT: March 2026 GSTR-3B → 21 April 2026, pre-loaded).
- **3-year time limit** for returns of tax periods from July 2025 onwards is flagged.
- **Sequential filing** (Sec. 37(4) / 39(10), from October 2022): the portal's search table lists only the latest 10 returns of a year, so April/May dates are often hidden; if a later return is filed, those months are shown as filed (**✓\***).
- A past-due return is shown **red** only when a portal check made after the due date covered that period; otherwise it is **orange "?"** (not yet checked) — no false alarms.

## Privacy, security and fair use

- All data stays on your computer (`gst_tracker_data.json`, excluded from Git by `.gitignore`).
- The program **never reads or solves the captcha** — a person types it. It never asks for or stores GST portal passwords.
- It searches one client at a time, at human pace, using the portal's own public *Search Taxpayer* function.
- Not affiliated with GSTN or CBIC. Due dates change by notification — always confirm critical dates on the official portal.

## Repository structure

```
desktop-app/        GST_Return_Tracker.py (single-file app), Run_GST_Tracker.bat, requirements.txt
chrome-extension/   GST Practice Helper (Manifest V3 Chrome extension)
tests/              test_engine.py — unit tests for the compliance engine
sample-data/        sample_clients.csv, sample_report.xlsx (dummy data)
docs/               Capstone_Report.md, screenshots
```

Run the tests: `python tests/test_engine.py`

## Capstone report

See **[docs/Capstone_Report.md](docs/Capstone_Report.md)** — problem statement, objectives, design, use of AI in development, testing, limitations and future scope.

## License

[MIT](LICENSE) © 2026 CA Vipin Jain
