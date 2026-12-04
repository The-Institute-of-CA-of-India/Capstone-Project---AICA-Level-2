# OmniBooks — Features and Unique Selling Points

**Bookkeeping, Oman VAT and Profit & Loss for small businesses, on the business's own computer.**
Designed by a Chartered Accountant, built with Claude. Version 2.0.

> Install one file, try it free for 30 days, then subscribe per authorised user. Your data never leaves your PC.

---

## 1. What OmniBooks is

OmniBooks is a complete set of books for a small business in Oman: a restaurant, a shop, a trader, a services firm, a contractor, or any small company that must file VAT. Every sale, purchase, payment and adjustment posts to a **double-entry ledger**. From that ledger the program builds the **Oman VAT return working**, the **Profit & Loss**, the **balance sheet** and the **cash flow statement**, with every figure traceable to the document behind it.

It runs as a desktop application on Windows (a local web application in its own window), stores everything in one database file on the customer's computer, and needs no internet connection to work.

---

## 2. Unique selling points

### USP 1 — The VAT return is a by-product, not a project
Most small businesses rebuild their books every quarter to file VAT. In OmniBooks the return working is laid out in the **seven sections of the Oman Tax Authority (OTA) return**, fills itself from the ledger, lets you **click any figure to see every transaction behind it**, and shows a **green tie-out** when the working agrees with the ledger VAT accounts. After submission you enter the OTA reference and **file & lock** the period; nothing can be posted into a locked period, and later corrections flow into the current period as adjustments. A **VAT audit file** (one row per VAT-relevant line, with document, party, VATIN and attachment) is ready for any OTA query.

### USP 2 — Audit-grade controls built in, not bolted on
- **No deletions, ever.** Documents are voided with a mandatory reason and a reversing entry; posted lines cannot be edited.
- **Hash-chained audit log.** Every insert, change and void is logged with user, time and before/after values; each entry carries a hash of the previous one and a *Verify whole chain* button proves nothing was tampered with.
- **Maker-checker approvals** above a configurable threshold; nobody can approve their own entry; month-end sign-off reserved to the accountant.
- **12 live exception rules (E01–E12)** – duplicate invoices, VAT not 5 % of net, input VAT without a VATIN or invoice copy, numbering gaps, days without sales, cash variances, future dates, VAT before registration, unmatched bank lines, return not tying – rolled into a **compliance health score** on the dashboard.

### USP 3 — Local by design: your data stays on your PC
One SQLite database file plus a folder of attached invoice copies, on the customer's own computer. No cloud account, no data abroad, no monthly internet dependency. **Automatic backup** every time the program closes, with an optional second copy to a OneDrive/Google Drive folder or USB drive, and a restore that keeps a safety copy. Optional **office-network mode** lets colleagues use their own browsers while the database stays on one PC.

### USP 4 — Made for Oman VAT, not adapted to it
OMR with three decimals (baisa) stored as integers – never floating point. The seven Oman VAT codes (SR, ZR, EX, OS, RC, IM, BL). Input VAT is claimed **only when the supplier has a VATIN** and the line is standard-rated, reverse-charge or import; otherwise the VAT becomes a cost and an exception. A **pre-registration guard** stops VAT appearing on documents dated before the VAT effective date. POS prices are treated as VAT-inclusive and split per receipt at 5/105. Tax invoices carry every particular the VAT law requires, with the Arabic and English title. An **invoice compliance checklist** helps configure the POS receipt.

### USP 5 — Three-minute setup with business-type presets
A setup wizard asks who you are, what kind of business you run and your VAT details, then loads a ready chart of accounts and sales channels for **restaurant / cafe, retail, trading / wholesale, services / clinic / salon, contracting / workshop or general business**. The core accounts the program posts to are always present, so VAT and statements work the same in every preset. Upload a logo once and it appears on screens, tax invoices and every Excel/PDF report.

### USP 6 — Roles and permissions a small business can actually use
Five built-in roles – **Administrator, Accountant, Manager/approver, Cashier/data entry, Viewer/auditor** – plus **custom roles** built by ticking any of 23 module permissions. Users see only the menus their role allows (the cashier never sees the profit). Default passwords must be changed at first login, five wrong attempts lock the account, idle sessions time out.

### USP 7 — Honest licensing with no hidden master password
30-day free trial from first run (recorded in three places so deleting the database does not reset it). Then a subscription **priced per authorised user** – inactive users are free – activated with a **cryptographically signed key** bound to the customer's Installation ID; it works offline and cannot be forged or edited. Vendor support uses **one-time, time-limited tokens** that the customer's administrator must authorise and can revoke, and every support action is audited. A locked-out administrator recovers the same way. There is no back door.

### USP 8 — Everything an external accountant or auditor asks for, in one click
The **Accountant pack** zips the trial balance, P&L, balance sheet, cash flow, general ledger, supplier and customer ageing, VAT audit file and expense analysis as Excel files for any period. A Viewer login gives the auditor read-only access to the live books.

### USP 9 — Built by a Chartered Accountant with AI, and it shows
The product was specified, tested and challenged by a practising CA and built with Claude from plain-language prompts. The result is 34 automated tests covering ledger and VAT acceptance cases, licensing and end-to-end screens, a self-check built into the EXE, and a demo company with ten weeks of realistic data that rebuilds itself so it always ends yesterday.

---

## 3. Feature list by module

### Sales
- **POS import** from any point-of-sale system that exports CSV; column mapping set once; one row per item line.
- Duplicate file and duplicate receipt detection; **sequence gap detection** (exception E04); preview before anything posts.
- VAT back-calculated per receipt (gross × 5/105) and compared with VAT on daily totals; rounding difference shown.
- **Manual daily sales** from the Z-report by channel and payment method when there is no POS file.
- **Tax invoices for credit customers** with gap-free sequential numbering, all VAT-law particulars, Arabic/English title, printable layout with logo.
- **Credit notes** linked to the original invoice with a mandatory reason; customer receipts; customer statements and ageing.
- **Online-platform / aggregator statements** (delivery apps, marketplaces): gross sales as revenue, commission and fees as expenses with their own input VAT – never just the net payout.
- POS item mapping to revenue accounts; sales analysis by day, channel, payment method, weekday, item and staff.

### Purchases and expenses
- Supplier invoices with line items per expense account, VAT code per line, due dates, and **attached photo or PDF** of the invoice (stored by SHA-256).
- Input-VAT recoverability rules: claimable only with a supplier VATIN and an SR/RC/IM code; otherwise posted to non-recoverable VAT and flagged.
- **Petty cash vouchers** with mandatory approver name and receipt attachment; petty cash top-ups; petty cash book with running balance.
- Supplier payments from bank, till or petty cash; supplier ledger and ageing (FIFO allocation).
- **Recurring entries** (rent, subscriptions) set up once and posted monthly.
- **Maker-checker approvals**: entries by data-entry users at or above a threshold wait for a manager.

### Cash and bank
- **Daily cash count**: expected deposit from POS cash sales less till payouts; over/short posted automatically; variances above tolerance flagged.
- **Bank statement CSV import** with duplicate protection; match lines to ledger entries or post them directly (bank charges, card settlements); lines unmatched for more than 30 days flagged.
- Card-clearing account for card settlements; payment-method clearing accounts for cash, card, bank, platform and credit.

### Accounting
- Double-entry ledger with balanced journals; journal numbers; period assignment; reversal entries.
- **Manual journals** (accountant only), **payroll journal** (monthly summary: wages, allowances, accommodation, visa fees), **fixed assets** register with straight-line depreciation runs.
- VAT settlement entries on filing; period locking enforced by database triggers.
- Chart of accounts with system accounts protected; VAT codes; suppliers; customers; payment methods; sales channels; bank accounts.

### VAT (Oman)
- Period calendar quarterly or monthly from the VAT effective date; first period runs to the end of its calendar quarter.
- Seven-section return working with drill-down, ledger tie-out, memo lines for blocked VAT, zero-rated/exempt purchases and out-of-scope sales.
- File & lock with OTA reference; corrections after locking go to the current period as adjustments.
- VAT audit file; invoice compliance checklist; expiry warnings for the VAT certificate, trade licence and lease.
- Not-registered mode: untick VAT in setup and the program issues plain invoices with no VAT anywhere.

### Reports and exports
- Profit & Loss (any period, with comparison period and cost-of-sales %), **balance sheet**, **cash flow statement** (direct method), trial balance, general ledger (one account or all).
- Supplier and customer ledgers and ageing; sales analysis; expense analysis by account or supplier; VAT audit file.
- Every report exports to **Excel and PDF** with the customer's logo; **Accountant pack** zip for a period.
- Dashboard: sales today, revenue and profit this month and year to date, cash and bank, receivables and payables, VAT payable so far, compliance score, 14-day sales chart, top items, recent activity, quick actions.

### Controls
- Exceptions dashboard with 12 rules, review-with-explanation workflow.
- Month-end checklist with live hints (days without sales, unmatched bank lines, recurring/payroll/depreciation status) and accountant sign-off.
- Hash-chained, append-only audit log with chain verification; database refuses deletes and edits of posted lines.

### Administration
- Setup wizard; company details; logo; business-type presets; VAT calendar.
- Users: add, deactivate, reset password; last login; lockout; session timeout.
- Roles & permissions: five built-in roles, custom roles over 23 permissions.
- Settings: approval threshold, cash and VAT tolerances, misc-expense limit, expiry warning days, auto-backup, backup copy folder, network mode, session minutes.
- Backup and restore (zip of database, attachments and logo); automatic backup on close; last 30 automatic backups kept.
- Licence screen with Installation ID, user count against the limit, key activation; support-access screen; administrator password recovery.
- Quick search across invoices, receipts, suppliers, customers, accounts and journals; dark mode.

### Packaging and delivery
- Per-user Windows installer (no administrator rights, no Python, no internet); upgrades keep the books.
- Portable copy that runs from a USB stick.
- Demo company with ten weeks of fictional data ending yesterday, rebuilt automatically; sample POS and bank files.
- 19-page illustrated user manual, quick-start sheet, credentials and activation sheet.
- Vendor key tool with a register of issued licences; 34 automated tests; EXE self-check.

---

## 4. How OmniBooks compares

The table describes typical alternatives in general terms; individual products vary.

| Need of a small Omani business | Spreadsheets / notebooks | Cloud accounting apps (typical) | Generic desktop accounting (typical) | Large / open-source ERPs (typical) | **OmniBooks** |
|---|---|---|---|---|---|
| Oman VAT return working in the OTA's seven sections, tied to the ledger, with drill-down and file & lock | Rebuilt by hand every quarter | Generic VAT reports; Oman-specific layout rarely | Country packs vary; often GCC-generic | Needs configuration or a localisation partner | **Built in, reconciled, locked after filing** |
| Data location | On the owner's laptop | Vendor's cloud, often abroad | Local | Local or cloud, server needed | **One file on the customer's PC; no cloud** |
| Works without internet | Yes | No | Yes | Depends | **Yes, including activation** |
| Audit trail | None | Change log, deletable in some | Varies | Yes, with setup | **Hash-chained, append-only, verifiable; no deletions** |
| Input-VAT recoverability rules (VATIN required) | Manual | Rarely enforced | Rarely enforced | Configurable | **Enforced per line, with exception** |
| POS import with duplicate and gap detection | No | Integrations for specific POS brands | Varies | Integration project | **Any POS CSV, mapping set once** |
| Maker-checker approvals and compliance score | No | Limited | Limited | Workflow engine, complex | **Built in, threshold-based** |
| Setup effort | None, but no structure | Hours, generic chart | Hours | Days to weeks, consultant | **Three-minute wizard with business presets** |
| Roles for a cashier who must not see profit | No | Usually yes | Sometimes | Yes | **Yes, plus custom roles** |
| Pricing model | Free | Per organisation per month, in USD, with add-ons | Per licence | Per user per month, implementation fees | **Per authorised user, local currency, 30-day trial, offline keys** |
| Vendor support access | n/a | Vendor staff may access the tenant | Varies | Varies | **One-time customer-authorised token, audited, revocable; no master password** |
| Hand-over to the external accountant / auditor | Bag of paper | Accountant login (cloud) | Backup file | Reports module | **One-click accountant pack + Viewer role** |
| Record retention (10 years under Oman VAT law) | Fragile | Depends on subscription staying active | Local files | Local or cloud | **Local database and backups the customer controls** |

---

## 5. Who it is for

- **Restaurants, cafes and shops** with a POS at the counter and a few staff: POS import, cash count and petty cash are the daily routine; the owner sees profit and VAT due every evening.
- **Trading, services, clinics, salons and contractors** with up to about fifteen users: credit customers and tax invoices, supplier bills with attachments, bank reconciliation, assets.
- **Accounting and audit firms** keeping books for many small clients: one installation per client, Viewer role for the auditor, accountant pack in one click, VAT audit file for OTA queries.

## 6. Technology

- Python, Flask and SQLite; served locally by Waitress and opened in an app-mode browser window; packaged with PyInstaller and Inno Setup.
- Money stored as integer baisa; `Decimal` arithmetic; `ROUND_HALF_UP`; no floating point in money paths.
- Ed25519-signed licence and support tokens (`cryptography`); PBKDF2 password hashing.
- Excel export via openpyxl, PDF via ReportLab, both carrying the customer's logo.
- 34 automated tests (pytest): ledger and VAT acceptance tests, licensing, end-to-end tests through the web client.

## 7. Roadmap

Code-signed installer · inventory and stock valuation · quotations, sales orders and purchase orders · Arabic interface and bilingual tax invoices · online activation and auto-update · multi-company switcher for accounting firms · Fawtara e-invoicing connector when the OTA publishes its specification · optional AI assistant ("ask your books") and receipt OCR.

---

*OmniBooks is designed & developed by CA Noor (Chartered Accountant). All company names and data in the demo are fictional. OmniBooks is not an ICAI or Oman Tax Authority system; confirm VAT treatments against the current law and OTA guidance.*
