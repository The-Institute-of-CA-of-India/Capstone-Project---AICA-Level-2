# OmniBooks showcase company — Al Noor Mini Market

A complete, fictional retail business with three months of books, ready to restore into OmniBooks and present:
dashboard, POS import, purchases with photos, approvals, VAT returns (one filed and locked, one open), exceptions,
every report and the accountant pack. Nothing here is real: company, people, suppliers, customers, VATINs and amounts
are all invented.

## Files in this folder

| File | Use |
|---|---|
| `Al_Noor_Trading_showcase_backup.zip` | **The company.** Restore it into OmniBooks (steps below). Contains the database and 60 "bill photo" attachments. |
| `pos_export_<today>_import_live.csv` | Today's POS sales, ready to import on camera. Receipt numbers continue from the books, so it imports cleanly. Regenerate for another day with `Make_todays_POS_file.bat`. |
| `bank_statement_to_import_live.csv` | The last three days of the bank statement, not yet in the books: import and match them live. |
| `Supplier_bills_and_vouchers_to_enter.md` | Four supplier bills and two petty cash vouchers to type live, with the figures and what each one demonstrates. |
| `pos_export_full_history_for_reference.csv` | The whole POS history already inside the backup, for reference only (importing it again is refused as a duplicate). |
| `Make_todays_POS_file.bat` | Regenerates today's POS file (keeps the receipt sequence). |

## Restore the company (two minutes)

1. Install OmniBooks and open it (desktop icon, the **real books**, not the DEMO). Log in as `admin` / `welcome123` and set any password when asked.
2. Go to **Backup / restore**. Under *Restore*, click *Choose File*, pick `Al_Noor_Trading_showcase_backup.zip`, click **Restore**, confirm.
3. You are logged out. Log in again as **admin / welcome123** (the showcase users do not ask for a password change).

Everything below is now on screen. To start again from scratch, restore the same zip once more.

## The company

| | |
|---|---|
| Legal name | AL NOOR TRADING LLC (fictional) · trading as **Al Noor Mini Market** |
| Business type | Retail shop (preset: Sales – goods / Sales – services, purchases for resale, stock adjustments) |
| VAT | VATIN OM1100000002, registered from 1 Jan 2026, quarterly returns |
| Books | 1 Sep 2026 to yesterday: about 5,100 POS receipts, 60+ supplier bills, payroll, depreciation, rent, petty cash, bank statement |
| Users | admin = Said Al Harthy (owner) · accountant = Noor · manager = Ravi Menon · cashier = Fatma Al Balushi — all `welcome123` |
| Suppliers | 9, including two without a VATIN (cleaning shop, transport) and the landlord (rent out of scope) |
| Credit customers | Golden Sands Hotel LLC (part-paid), Star Catering Services SPC (unpaid) |

## What each screen shows

| Screen | What you will see | Why it matters |
|---|---|---|
| Dashboard | Revenue and profit for the month, cash & bank, receivables / payables, VAT payable so far in Q4, compliance score, 14-day sales chart, top items | The owner's daily view |
| Import POS sales | Choose today's file → Check file → preview of ~65 receipts → Confirm | Duplicate and gap checks, VAT split per receipt, zero-rated items (rice, milk, eggs, bread) shown separately |
| Approvals | One bulk packaging order (OMR 240 + VAT) entered by the cashier three days ago, waiting | Maker-checker |
| New supplier invoice | Type one of the bills from the list | Input VAT only with a VATIN; the cleaning shop's VAT becomes a cost |
| VAT returns | **Q3 2026 (Jul–Sep): FILED and locked**, OTA reference OTA-ACK-2026-Q3-0045871. **Q4 2026 (Oct–Dec): OPEN**, green tie-out, net payable about OMR 153 so far | Drill-down, file & lock, zero-rated supplies in section 1 |
| Exceptions | About nine open: six E03 (the cleaning shop charged VAT without a VATIN; two petty cash vouchers claimed VAT without a receipt attached), one E04 (a missing receipt number), two E06 (cash variances) | Each one is a real story to explain |
| Bank reconciliation | Statement imported and matched to date; one "CARD TERMINAL RENTAL" line left unmatched; import the live CSV for the last three days and match them | Matching and posting from a bank line |
| Profit & Loss | November: revenue about OMR 8,000, cost of sales about 64 %, small profit; Sep–Nov to date: revenue about OMR 24,900 | Use the comparison period (October) |
| Balance sheet / Cash flow | Bank, till, petty cash, receivables, payables, output and input VAT, VAT payable to OTA (Q3 settlement), assets less depreciation, capital, profit to date | Balanced; cash flow by document type |
| Ageing | Supplier ageing with November balances; customer ageing with the hotel's part-paid invoice and the caterer's unpaid one | FIFO allocation |
| Accountant pack | One zip with all statements in Excel | For the external accountant |
| Roles & permissions | Log in as `cashier` to show the reduced menu | Access control |
| Licence | Trial status and Installation ID (paste the presentation key to show activation) | Commercial model |

Figures move slightly each day because the books run to yesterday; the ones above were taken on 3 December 2026.

## Suggested order for a recording

Dashboard → Import POS sales (today's file) → Approvals (approve the packaging order as manager) → New supplier
invoice (bill 1 from the list) → VAT returns (Q4 drill-down, then Q3 locked) → Exceptions → Bank reconciliation
(import the live CSV, match two lines) → Profit & Loss with comparison → Balance sheet → Accountant pack → Roles.

## Rebuilding the showcase

`source\OmniBooks\tools\showcase\build_showcase.py` regenerates everything in about ten seconds (books always end
yesterday). Run it from the OmniBooks folder with the project's Python: `.venv\Scripts\python.exe tools\showcase\build_showcase.py`.
