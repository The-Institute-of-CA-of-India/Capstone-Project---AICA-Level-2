# NCE Financials

Desktop application for the financial statements and tax audit forms of Indian non-corporate entities (proprietorships, firms, HUFs, trusts, societies and AOPs).

- Balance Sheet, Statement of Profit and Loss, notes and cash flow in the layout of the ICAI Guidance Note for Non-Corporate Entities
- Trial balance and vouchers read directly from Tally (read-only), or a trial balance imported from Excel or CSV
- Turnover, ageing of debtors and creditors, fixed assets, capital accounts, borrowings and investments filled from the books and Tally vouchers
- Depreciation worked out where the books have none, as a journal for approval
- "Get everything from Tally": both years, turnover, ageing, fixed assets, schedules and tax audit in one step
- One mapping for the statements, schedules and tax audit, for both years and later imports
- Name, PAN, GSTIN and address read from the GST and income-tax portals inside the application. ID and password are typed in for the user and saved encrypted by Windows for that Windows user; signing in, opening the profile and reading the details are automatic, and only the captcha or OTP stays with the user
- Tax audit working: Form 3CB / 3CD up to FY 2025-26, and Form 26 from tax year 2026-27
- Export to Excel, Word and PDF

It is a preparation aid. It is not endorsed by ICAI, and it does not audit, certify, sign or upload anything. A Chartered Accountant must review every output.

## Run

Needs Windows and Python 3.13 or later. Missing libraries are installed on the first start.

```
python nce_financials.py
python nce_financials.py --selftest
```

## Build a copy that runs without Python

Run `Installer/build/build.ps1` in PowerShell with Python 3.13 installed. It creates `Installer/NCE Financials <version>.zip`.

## Data

Client data is stored only on the computer, in the `NCE_Financials_Data` folder of the Windows user. Never add client data to this repository.
