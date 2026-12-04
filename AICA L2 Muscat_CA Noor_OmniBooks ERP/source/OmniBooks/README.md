# OmniBooks v2.0

**Bookkeeping, Oman VAT & P&L for small businesses** - designed & developed by **CA Noor** (Chartered Accountant) ·
[noor36399@gmail.com](mailto:noor36399@gmail.com)

OmniBooks keeps a full double-entry ledger on the customer's own Windows computer (no cloud, no internet needed),
builds the quarterly **Oman VAT return working** straight from the books, and produces **Profit & Loss, balance sheet,
cash flow, ageing** and management reports with Excel/PDF export. It ships with a **30-day free trial**; after that a
subscription key, priced **per authorised user**, keeps it running.

---

## 1. Installation (customer)

One file: **`OmniBooks_Setup_2.0.exe`**. No Python, no internet, no administrator rights.

1. Double-click the Setup file. If Windows shows "Windows protected your PC", click **More info > Run anyway**.
2. Click **Next** and **Install**. The program goes to `%LOCALAPPDATA%\Programs\OmniBooks` and appears in
   *Settings > Apps*; a desktop icon and a Start-menu group are created.
3. Open **OmniBooks**. Log in as `admin` / `welcome123`, set your own password, then complete the **Setup wizard**
   (company details, business type, VAT details, logo). That is all.

**Try it first:** *Start menu > OmniBooks > OmniBooks DEMO company* opens a separate fictional restaurant with two
months of data. The demo never touches the real books (log in as `admin` / `welcome123`).

**Upgrading:** run the new Setup file; books, backups, logo and settings are kept.
**Uninstalling:** *Settings > Apps > OmniBooks > Uninstall*. The `data` and `backups` folders are kept.

### Starter users

| User | Role | Can do |
|---|---|---|
| `admin` | Administrator | Everything: users & roles, company setup, settings, licence, backup, plus all accounting |
| `accountant` | Accountant | All accounting and VAT work, masters, audit log |
| `manager` | Manager / approver | Approvals, supplier payments, credit notes, voids, reports, exceptions |
| `cashier` | Cashier / data entry | POS import, daily sales, cash counts, supplier invoices (large ones go for approval) |

Initial password for all four: `welcome123` (must be changed at first login). Deactivate the ones you do not need -
only **active** users count against the licence. A fifth built-in role, **Viewer / auditor**, is read-only.
Administrators can create any number of **custom roles** (Admin > Roles & permissions) by ticking modules.

---

## 2. What it does

| Area | Features |
|---|---|
| Sales | POS CSV import (duplicate and gap detection, VAT-inclusive back-calculation per receipt), manual daily sales from the Z-report, gap-free tax invoices and credit notes, customer receipts, online-platform / aggregator statements |
| Purchases | Supplier invoices with attached copies, input-VAT recoverability rules (VATIN required), petty cash vouchers and top-ups, supplier payments, recurring entries, maker-checker approvals above a threshold |
| Cash & bank | Daily cash count with over/short posting, bank statement CSV import and matching, card-clearing settlement |
| Accounting | Manual journals, payroll journal, fixed assets with straight-line depreciation, VAT settlement entries, period locking |
| VAT (Oman) | Period calendar (quarterly or monthly), 7-section return working with drill-down to every transaction, ledger tie-out, file & lock with OTA reference, VAT audit file, invoice compliance checklist, pre-registration guard |
| Reports | P&L (with comparison), balance sheet, cash flow (direct), trial balance, general ledger, supplier/customer ledgers & ageing, sales and expense analysis - all to Excel/PDF with the customer's logo; one-click **Accountant pack** (zip of all statements) |
| Controls | Hash-chained, tamper-evident audit log; no deletions (void + reversal only); 12 exception rules (E01-E12) with a **compliance health score** on the dashboard; month-end checklist with sign-off |
| Administration | Roles & permissions matrix, user lockout after 5 wrong passwords, session timeout, company setup wizard with business-type presets (restaurant, retail, trading, services, contracting, general), automatic backup on close with optional second copy to a cloud/USB folder, optional **office-network mode** |
| Licensing | 30-day trial (5 users), offline signed licence keys per installation, per-user cap, 7-day grace after expiry, vendor support access and admin password recovery by one-time signed tokens |

---

## 3. Daily / monthly routine

**Daily (cashier / manager):** import the POS file (or enter daily sales) · cash count · supplier invoices with photo ·
petty cash vouchers (approver name required).
**Monthly (accountant):** run recurring entries · payroll journal · depreciation · import and match the bank statement ·
clear exceptions · tick the month-end checklist · sign off.
**Quarterly:** open *VAT returns*, check the green ledger tie-out, submit on the OTA portal, enter the acknowledgement
number and **File & lock**. Corrections after locking go into the current period as adjustments.

---

## 4. Licensing & support (how customers interact with the vendor)

* **Licence screen** shows the trial status, the **Installation ID** and the number of users in use.
  To buy or renew, the customer sends the Installation ID and the user count; the vendor issues a signed key that
  the customer pastes in. No internet is needed; keys cannot be forged or edited.
* **Forgotten administrator password:** login screen > *Forgotten administrator password?* > request code > vendor
  sends a one-time reset token. Other users are reset by an administrator under *Admin > Users*.
* **Vendor support access:** there is no hidden master password. The administrator generates a one-time request code
  under *Admin > Support access*; the vendor's signed token opens a time-limited session that is fully audited and can
  be revoked by the customer at any time.
* **Network mode:** set `lan_mode = 1` (Admin > Settings), restart, allow the program through Windows Firewall, and
  colleagues can open `http://<this PC's IP>:5000` in their browser. The database stays on this PC; back it up.

---

## 5. For the developer

```
OmniBooks\                 product (this folder)
  app\                     Flask application: views.py (screens), views_system.py (setup, licence, roles, support),
                           licence.py (keys/trial), permissions.py (roles), seed.py (presets), services\ (business rules)
  tests\                   34 automated tests: acceptance (ledger/VAT), licence, end-to-end through the web client
  packaging\               OmniBooks.spec (PyInstaller), OmniBooks.iss (Inno Setup), build_installer.ps1
  data\ / data_demo\       customer database (books.db) / demo database (demo.db) - never shipped except demo
..\vendor\                 PRIVATE: private_key.pem, keygen.py (issue keys / tokens), issued_licences.csv
..\OmniBooks_Setup_2.0.exe the deliverable, produced by build_installer.ps1
```

* **Run from source:** `setup_windows.bat` once, then `Start OmniBooks.bat` / `Start DEMO.bat`. `Run tests.bat` runs pytest.
* **Build:** `powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1` (needs Inno Setup 6). The Setup
  file is copied one folder up.
* **Rename the product:** `app\brand.py` (name, version, trial length, price text, default password), the three names in
  `packaging\` and the icon files in `app\static\icons\`.
* **Issue a licence:** `..\vendor\keygen.bat` (see `..\vendor\README.md`). The public half of the signing key lives in
  `app\licence.py` (`PUBLIC_KEY_B64`); a test checks it matches `vendor\public_key.b64`.
* **Record retention:** advise customers to keep the database, backups and attachments for 10 years (15 for capital
  assets) under the Oman VAT Law.

---

## Support

**CA Noor** · [noor36399@gmail.com](mailto:noor36399@gmail.com) - subscriptions, training, customisation and support.
Tax invoices issued to the customer's own clients never carry the developer credit; the credit on Excel/PDF reports can
be switched off (`show_developer_credit = 0`).
