# Tally Business Dashboard (offline, for TallyPrime)

**Author:** CA Rasik Chauhan, Rasik Chauhan & Associates  |  **Programme:** AICA Level-2 Capstone Project

A Windows desktop application (one Go executable with an embedded web interface) that reads live from TallyPrime (port 9000), or from Tally CSV files when Tally is not running, and turns the books into reports a CA, CFO or bank manager can use. It works fully offline.

## Problem it solves
Tally gives vouchers and ledgers but not ready management reports, bank-ratio working, tax-audit data or reconciliations. Professionals rebuild these in Excel every month. This tool produces them in seconds.

## Features
- MD report, CEO summary, MIS, Management report with annexures, period comparison, site-wise (cost-centre) and state-wise profit
- **Ratio sheet (business health check):** current, quick and cash ratio, GP / EBITDA / net margin, capital employed, ROCE, debt-equity, TOL/TNW, interest coverage, DSCR, debtor / creditor / stock days, turnover ratios, employee ratios, EPS, P/E, P/B, DuPont and a health score
- Bank reports: MSOD / drawing power, bank ratios, CMA data, monthly P&L
- Statutory: TDS check, **Form 3CD clause-wise report** (cash payments, TDS defaults, loans above limits, etc.), depreciation, **GSTR-2B reconciliation**
- Debtors, creditors, MSME payment due, cash control, receipts and payments
- Excel / CSV export of every table, print-ready PDF report

## How to run
1. Install and run `TallyDashboard_Setup.exe` (Windows), or build from `Source/` with Go 1.24: `go build -o TallyDashboard.exe .`
2. Open TallyPrime with the company and enable ODBC / port 9000, then pick the company in the dashboard.
3. No Tally? Choose "Open data from a folder" and select `Demo_Data/Demo_Steel_Data`.

## Demo data
`Demo_Data/` holds an invented steel-manufacturing company (Demo Steel & Alloys Pvt Ltd, 4 states, FY 2025-26 continuing to 2026-27) with masters and vouchers XML that can be imported into a **new, empty** Tally company, CSV tables the dashboard reads directly, a sample GSTR-2B file, and a test guide listing planted exceptions (cash violations, TDS defaults, etc.). All names, PANs and GSTINs are invented.

## Screenshots
See the `Screenshots/` folder.

## Video
Project demonstration: https://drive.google.com/file/d/1kkliz0dl-XxRt3EdRbjtEYLUgTv_QLpb/view?usp=sharing

## Note
The licence secret in `Source/license.go` is a placeholder; replace it with your own long random value before building a licensed edition.
