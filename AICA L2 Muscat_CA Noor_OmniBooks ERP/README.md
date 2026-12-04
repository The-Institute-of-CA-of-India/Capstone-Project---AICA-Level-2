# OmniBooks ERP â€” AICA Level 2 capstone project

**Bookkeeping, Oman VAT return and Profit & Loss for small businesses, on the business's own computer.**
AI for Chartered Accountants â€“ Level 2 Â· ICAI Muscat (Oman) Chapter Â· **CA Noor** (Membership no. 315275)
Built with Claude from plain-language prompts; no code written by hand. Version 2.0.

OmniBooks is a complete set of books for a small business in Oman â€“ a restaurant, a shop, a trader, a services
firm or a contractor â€“ that must file VAT. Every sale, purchase, payment and adjustment posts to a double-entry
ledger; from that ledger the program builds the Oman VAT return working (seven OTA sections, drill-down, ledger
tie-out, file & lock), the P&L, the balance sheet and the cash flow, with every figure traceable to its document.
It installs from one file, needs no internet, keeps the data in one database file on the customer's PC, and comes
with a 30-day free trial followed by a subscription priced per authorised user, activated with offline signed keys.

Full feature list and the comparison with other ERP / accounting software: **[docs/FEATURES_AND_USP.md](docs/FEATURES_AND_USP.md)**.

---

## What is in this folder

| Path | What it is |
|---|---|
| `software/OmniBooks_Setup_2.0.zip` | **The software**: Windows installer `OmniBooks_Setup_2.0.exe` (21 MB, per-user install, no admin rights, no Python, no internet), SHA-256, quick-start, licence key and credentials sheet. Zipped because this repository ignores `*.exe`. |
| `software/OmniBooks_User_Manual_PDF.zip` | 19-page illustrated user manual (PDF, zipped for the same reason). |
| `OmniBooks_Presentation_Licence.lic` | **Activation key**: 12-month, 10-user evaluation licence (Licence screen â†’ paste â†’ Activate; works offline). |
| `Credentials_and_Activation.txt` | Login credentials, demo-company instructions, the key in text form, how customers activate, support procedure. |
| `source/OmniBooks/` | Complete source code: Flask application (`app/`), 34 automated tests (`tests/`), PyInstaller + Inno Setup packaging, launcher, batch files, developer README. |
| `docs/FEATURES_AND_USP.md` | Features by module and unique selling points versus spreadsheets, cloud accounting, desktop accounting and large ERPs. |
| `docs/OmniBooks-Interactive-Pitch-Deck.html` | 22-slide interactive pitch deck with simulations (open in Edge/Chrome; F full screen, N notes). |
| `docs/Speaker script - OmniBooks pitch (4 members).md` | Presentation script for the four presenters, with timings and hand-over lines. |
| `docs/Sales_and_Licensing_Guide.md` | Positioning, pricing model, licence operations, security model, roadmap. |
| `docs/INSTALL.txt` | One-page quick start for customers. |
| `docs/Video_Script_OmniBooks.md` | Seven-minute presentation / video script with click-by-click directions. |
| `showcase/` | **Showcase company "Al Noor Mini Market"**: a fictional retail business with three months of books (5,100 POS receipts, 63 bills with photos, filed Q3 and open Q4 VAT returns, exceptions, ageing). Restore `Al_Noor_Trading_showcase_backup.zip` via *Backup / restore*; then import today's POS file and the bank file live. See `showcase/Showcase_Guide.md`. |
| `vendor/` | Licence-key tool (`keygen.py`), its README, the public key and the register of issued keys. The private signing key is deliberately **not** included. |

## Try it in five minutes

1. Unzip `software/OmniBooks_Setup_2.0.zip` and run **OmniBooks_Setup_2.0.exe** (Windows 10/11). If SmartScreen appears: *More info â†’ Run anyway* (the installer is not yet code-signed).
2. Live simulation: *Start menu â†’ OmniBooks â†’ OmniBooks DEMO company*. Log in as **admin / welcome123**. The fictional restaurant has ten weeks of data ending yesterday: dashboard, POS import, approvals, VAT return working, exceptions, P&L, balance sheet, accountant pack, roles, licence.
3. Real books: desktop icon **OmniBooks**, log in as `admin` / `welcome123`, set a password, complete the three-minute setup wizard (company, business type, VAT details, logo).
4. Activation: *Licence â†’ paste the contents of `OmniBooks_Presentation_Licence.lic` â†’ Activate*. The trial already allows every feature for 30 days.

Starter users on a new installation: `admin` (Administrator), `accountant`, `manager`, `cashier` â€“ initial password `welcome123`, changed at first login.

## Run from source (developers)

```
cd source/OmniBooks
setup_windows.bat          # creates .venv and installs Flask, waitress, openpyxl, reportlab, cryptography
"Start DEMO.bat"           # demo company on http://127.0.0.1:5001
"Start OmniBooks.bat"      # real books on http://127.0.0.1:5000
"Run tests.bat"            # 34 pytest tests: ledger & VAT acceptance, licensing, end-to-end
```

Build the installer: `powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1` (needs Inno Setup 6).

## Highlights

- **Oman VAT**: OMR in integer baisa (no floating point), seven VAT codes, input VAT only with a supplier VATIN, VAT-inclusive POS prices split at 5/105 per receipt, pre-registration guard, VAT audit file, invoice compliance checklist.
- **Controls an auditor accepts**: no deletions (void + reversal), hash-chained audit log with chain verification, maker-checker approvals, twelve exception rules, compliance score, month-end checklist with sign-off.
- **Roles**: Administrator, Accountant, Manager, Cashier, Viewer plus custom roles over 23 permissions; menus follow the role.
- **Reports**: P&L with comparison, balance sheet, cash flow, trial balance, ledgers, ageing, analysis â€“ Excel/PDF with the customer's logo; one-click accountant pack.
- **Setup**: wizard with six business-type presets (restaurant, retail, trading, services, contracting, general).
- **Licensing**: 30-day trial, Ed25519-signed keys bound to the Installation ID, per-user cap, grace period; vendor support by one-time customer-authorised tokens â€“ no master password.
- **Local by design**: one SQLite file, automatic backup on close with a second copy to cloud/USB, optional office-network mode.

## How it was built

Six structured prompts to Claude (role â†’ outcome â†’ constraints â†’ proof): the restaurant client brief (day 3), "make it universal and sellable", roles / UI / licensing model / support access, decisions, packaging, and the pitch deck. The speaker script and the deck's prompt slide show each prompt and what it produced.

---

*All company names and data in the demo are fictional. OmniBooks is a course project, not an ICAI or Oman Tax Authority system; confirm VAT treatments against current law and OTA guidance. Designed & developed by CA Noor Â· noor36399@gmail.com*
