# Payroll Connect

**Intelligent Payroll & Tax Compliance System**

| | |
|---|---|
| **Developer** | CA Chetana Shetty (M.No. 158416, Batch No. 123, Goa) |
| **Project** | Developed as part of the **ICAI AICA Level 2 Capstone Project** |
| **Platform** | Windows 10 / 11 desktop (Python 3.11+, PySide6) |
| **Licence** | MIT |

Payroll Connect is a pair of Windows desktop applications that carry a monthly payroll from an employer to its Chartered Accountant and back:

| Application | Used by | Purpose |
|---|---|---|
| **Payroll_Client.exe** | Employer / HR | Company and employee master, monthly salary entry (on screen, from the Excel template, or from the employer's own salary sheet), validation, encrypted `.payroll` file to the CA, import of the CA-approved payroll, payslips and bank payout file |
| **Payroll_CA.exe** | CA office (many clients) | Opens client files, keeps a historical register, records tax declarations, projects annual taxable salary, computes monthly TDS (salary and incentive), compares regimes, flags anomalies, finalises the month, returns the approved payroll, reports, tax-configuration approval, audit trail |

> **Download the Windows apps:** <(https://github.com/aicachetana/Capstone-Project---AICA-Level-2/releases/tag/PayrollConnectv1.0)> (Payroll_Client_v1.0.zip and Payroll_CA_v1.0.zip). Extract each ZIP and run the .exe inside; demo login in section 3.

> **Status.** A capstone prototype, tested with synthetic data and reconciled locally against real workbooks that are **not** included here. It is **not production-ready**. Before practical use it needs CA verification of the tax configuration against the statute, independent checking against manually verified computations, and user acceptance testing.

---

## 1. Features

### Two screen modes
- **Simple mode (default).** Fewer buttons. Edit or delete any figure without typing a reason, with no approve / lock / reopen cycle. **Finalise** computes TDS and approves in one click, and a finalised month can still be edited. **Delete row / Delete month / Delete employee / Delete this import**. Files are protected with a **file password** agreed between client and CA, so no key-card exchange is needed.
- **Full mode** (Settings › General › Screen mode). Versions that are never overwritten, approval and locking, a reason for every change, the Audit Trail screen, and key cards with digital signatures.
- Both modes use the same database and the same calculation engine. Every change is written to the tamper-evident audit trail in both modes.

### Payroll and TDS engine (`core/`)
- All money is `Decimal`. Earned salary uses configurable proration (per component or on gross) and a rounding policy.
- **Annual taxable salary = actual approved months + current month + projection of the current salary for the remaining months of employment.** It is never "monthly salary × 12". For a client taken on mid-year, the months not received are assumed equal to the first salary received (a setting).
- **Monthly TDS = (annual tax − TDS already deducted − previous-employer TDS) ÷ remaining pay periods.** It is never negative, and excess deduction is flagged.
- Tax caused by incentives, bonus and arrears is measured incrementally and shown separately: it is either spread over the remaining months or deducted in the month paid.
- Old and new regime, rebate, surcharge with marginal relief, cess, rounding, and the higher rate where PAN is missing.
- **Year-wise statutory configuration** in `tax_configs/*.json` (validated by `schema.json`): FY 2025-26 under the Income-tax Act 1961 (s.192), and tax year 2026-27 under the Income-tax Act 2025 (s.392). Nothing statutory is hard-coded. A configuration must be **approved by the CA inside the application** before any TDS is computed, and each computation stores the configuration version it used.
- No AI language model is used to calculate tax.

### Data entry and import
- Grid editing: gross, deductions and net recompute immediately.
- **Fixed Excel template**: download a ready workbook for the month (employees and fixed salary pre-filled; PAN and bank numbers are never written), fill it, then import it without a mapping screen.
- **Import of the employer's own salary sheet** (`.xlsx`, `.xls`, `.csv`). Columns are matched automatically (synonym dictionary plus text similarity) and FIXED and EARNED groups are told apart. The confirmed mapping is remembered per client.
- Historical months and the CA's own annual "Workings" sheet can be imported as history.
- **Delete this import** removes exactly what one import created.

### Secure exchange between client and CA
- **Key mode:** X25519 key agreement, HKDF, AES-256-GCM encryption, an Ed25519 signature and a SHA-256 file hash. Keys are exchanged once as public "key cards".
- **Password mode:** scrypt-derived key with AES-256-GCM. The password is agreed by phone and can be remembered per company, stored encrypted.
- Tampered or duplicate files are refused. A client's first file also carries its year-to-date paid months, so the CA projects from actuals.

### Security
- Logins use scrypt password hashes, four roles (admin / reviewer / preparer / viewer), lockout after 5 failures and an idle session lock.
- PAN and bank account numbers are encrypted (AES-GCM) with a data key unlocked by the user's password, and masked on screens.
- Hash-chained audit trail with *Verify integrity*; SQLite `secure_delete`.
- Password-encrypted backups and a retention purge (8 years minimum).

### Local AI-assisted review
No payroll data leaves the computer, and there is no network code.
- Anomaly detection: explainable rules plus a scikit-learn Isolation Forest, with the reasons shown.
- Column-mapping suggestions, a template-based review summary, and rule-based tax-planning alerts.

### Reports (Excel / PDF)
- Salary sheet in the client's own column layout, payslips, and TDS summary (salary vs incentive).
- Bank payout (Excel / NEFT CSV), employee tax computation with regime comparison, submitted-vs-approved reconciliation, and annual salary register.

**Out of scope by design:** automatic PF / ESI / PT / LWF computation (these are entered or imported), statutory returns, Form 16.

---

## 2. Installation (from source)

Requires Windows 10/11 and **Python 3.11 or later** (developed and tested on Python 3.15.2).

```powershell
cd PayrollConnect
```

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install --upgrade pip
```

```powershell
pip install -r requirements.txt
```

## 3. Operating instructions

### Start the applications

```powershell
python Payroll_Client.py
```

```powershell
python Payroll_CA.py
```

On first start, each application asks you to create its **administrator account**. The password must be at least 8 characters with letters and digits. It also unlocks the encryption of PAN and bank numbers, so keep it safe; a second admin user is a useful fallback.

### Demo login for evaluators

Neither application has a built-in password. On first start on any computer, create the administrator account with these demo details and use only the synthetic company Business Solutions Pvt Ltd:

| Item | Client app | CA app |
|---|---|---|
| First start | Create the administrator account | Create the administrator account |
| Username | `admin` | `admin` |
| Password | `Demo@2026` | `Demo@2026` |
| Demo data | **Settings › General › Load synthetic demo data** | Receives the client's file |
| File password (client → CA and back) | `Sunrise@2026` | `Sunrise@2026` |

These demo credentials protect only synthetic demonstration data. Never use them for real client payroll.

Data is stored outside the program folder, in `%LOCALAPPDATA%\PayrollConnect\client\` and `%LOCALAPPDATA%\PayrollConnect\ca\` (database, `exports\`, `backups\`, `logs\`). Set `PAYROLLCONNECT_HOME` to use another location.

### Demonstration with synthetic data (Simple mode)

| Step | Application | Action |
|---|---|---|
| 1 | Client | **Settings › General › Load synthetic demo data**. This loads the fictitious company *Business Solutions Pvt Ltd* (code BSPL): 16 employees with April–October history |
| 2 | Client | **Monthly Salary**: choose November › **Prepare / open month** › edit an incentive cell (gross and net update at once) |
| 3 | Client | Optionally, **Download Excel template…**, change figures in Excel, then **Import filled template…** |
| 4 | Client | **Submit Payroll to CA** › select November › **Submit selected to CA…** › set a file password (6+ characters) › save the `.payroll` file |
| 5 | CA | **Tax Configuration** › review and **Approve** the year (needed once per tax year) |
| 6 | CA | **Import Client Payroll › Open .payroll package…** › same password › **Import**. TDS is computed automatically |
| 7 | CA | **Payroll Review & TDS**: check the figures, use **Annual Tax Computation** for detail and regime comparison, then **Finalise** |
| 8 | CA | **Import Client Payroll › Export approved package…** › send the `.approvedpayroll` file to the client |
| 9 | Client | **Import Approved Payroll** › open the file › **Reports**: payslips, bank payout, salary sheet |

Switch to **Full mode** (Settings › General › Screen mode, then restart) to show versions, approvals, override with reason, key cards and the audit trail.

### Sample files

`sample_data/` holds fictitious files for trying the import screens. Recreate them at any time with `python -m sample_data.make_sample_files`.

| File | Use it in |
|---|---|
| `Business Solutions_Employee_Master.csv` | Import from Excel › *Employee master only* |
| `Business Solutions_Salary_Sheet_Nov_2026.xlsx` | Import from Excel › *Monthly salary sheet* (client's own layout; every heading maps automatically) |
| `Business Solutions_Salary_Template_Dec_2026.xlsx` | Monthly Salary › **Import filled template…** (company code BSPL) |

All names, PANs and bank numbers in these files are generated and fictitious.

Full step-by-step manuals: [Client](documentation/04_User_Manual_Client.md), [CA](documentation/05_User_Manual_CA.md), and the one-page [explainer for the viva](documentation/12_How_to_Explain_the_App.md).

---

## 4. Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"; python -m pytest -q tests
```

The suite has **82 tests**: tax engine, TDS engine, payroll engine, end-to-end integration (packages, password files, backup, audit, deletes, template, import undo), column mapping and anomalies, and offscreen UI smoke tests of both applications in Full and Simple mode.

The two local-reconciliation tests read confidential workbooks from outside the repository and are **skipped automatically** when those files are absent. On a clean copy of this repository the result is **80 passed, 2 skipped**. On the developer's PC, with the workbooks present, 81 passed and 1 failed; the cause is recorded in [documentation/07_Testing_Report.md](documentation/07_Testing_Report.md).

To save screenshots of every screen during the tests (synthetic data only), set `PAYROLLCONNECT_SCREENSHOTS=1` and `QT_QPA_FONTDIR=C:\Windows\Fonts`. They are saved to `docs/screenshots/`.

---

## 5. Building the Windows executables (.exe)

PyInstaller is listed in `requirements.txt`. From the project folder, with the virtual environment active:

```powershell
powershell -ExecutionPolicy Bypass -File build_scripts\build.ps1
```

The script runs the tests and then builds both applications with PyInstaller (`build_scripts\Payroll_Client.spec`, `build_scripts\Payroll_CA.spec`). It then runs a headless self-test of each packaged program, which processes a full client → CA → client cycle on synthetic data in a temporary folder.

`build.ps1` stops if any test fails. If the reconciliation test fails only because of local workbooks, build each app directly instead:

```powershell
python -m PyInstaller --noconfirm --clean build_scripts\Payroll_Client.spec
```

```powershell
python -m PyInstaller --noconfirm --clean build_scripts\Payroll_CA.spec
```

Output:

```text
dist\Payroll_Client\Payroll_Client.exe
dist\Payroll_CA\Payroll_CA.exe
```

To self-test a build, run `dist\Payroll_CA\Payroll_CA.exe --selftest result.json`; the file `result.json` shows 7 of 7 steps passing.

- These are one-folder builds. Distribute each folder whole (zip it), because the `.exe` needs the `_internal` folder beside it. Python is not needed on the target PC.
- `build_scripts\create_shortcuts.ps1` creates desktop shortcuts.
- Both executables were built and self-tested on the development PC (Windows 11, Python 3.15.2, PyInstaller 6.22.3). They have not been tried on a second PC.
- Do not commit `dist/` to GitHub. Attach the zipped folders to a GitHub Release instead.

More detail: [documentation/10_Installation_and_Build.md](documentation/10_Installation_and_Build.md).

---

## 6. Project structure

```text
PayrollConnect/
├── Payroll_Client.py / Payroll_CA.py   entry points (also the PyInstaller targets)
├── client_app/      main.py; screens/exchange.py (submit to CA, import approved)
├── ca_app/          main.py; screens/packages.py (client files), screens/tax.py (declarations, tax computation)
├── ui_common/       theme, widgets, login and session lock, main window, shared pages, packaged self-test
├── core/            money, fy, tax_config, tax_engine, tds_engine, payroll_engine, validators,
│                    anomaly_detection, column_mapping, review_summary, security
├── services/        auth, payroll_service, exchange_service, import_service, review_service, backup_service
├── database/        connection, models, repository, audit; migrations/*.sql
├── import_export/   excel_import, salary_template, payroll_exchange (encrypted packages)
├── reports/         salary_sheet, payslip, tds_summary, tax_computation, other_reports
├── tax_configs/     schema.json, FY_2025_26.json, TY_2026_27.json
├── sample_data/     demo_data.py, make_sample_files.py and synthetic sample files
├── assets/          application icons
├── tests/           pytest suite
├── documentation/   01–12: gap analysis, SRS, design, manuals, methodology, testing, upload guide, build, presentation
├── docs/screenshots/ screenshots generated from synthetic data
├── build_scripts/   PyInstaller specs, build.ps1, create_shortcuts.ps1
├── requirements.txt, LICENSE, .gitignore
```

## 7. Confidentiality

- This repository contains **no real employee data, PAN, bank details, client workbooks, databases, payroll packages, backups, key cards, passwords or API keys**. All demonstration data is synthetic.
- The supplied `.gitignore` blocks databases, packages, backups, key cards and any spreadsheet outside `sample_data/`. Check `git status` before every commit anyway.
- The application has no network code and sends nothing to any external AI service.
- Encryption keys are generated per installation and stored encrypted in the local database. No key or password is embedded in the source code. The passwords that appear in `tests/` and `sample_data/` only protect throw-away databases created during tests.

## 8. Documentation

| # | Document |
|---|---|
| 01 | [Field mapping and gap analysis](documentation/01_Field_Mapping_and_Gap_Analysis.md) |
| 02 | [Software requirements specification](documentation/02_SRS.md) |
| 03 | [Architecture, data-flow and ER diagrams](documentation/03_Architecture_and_Design.md) |
| 04 | [User manual – Client application](documentation/04_User_Manual_Client.md) |
| 05 | [User manual – CA application](documentation/05_User_Manual_CA.md) |
| 06 | [Payroll and TDS computation methodology](documentation/06_Payroll_Computation_Methodology.md) |
| 07 | [Testing report](documentation/07_Testing_Report.md) |
| 08 | [Tax rule verification register](documentation/08_Tax_Rule_Verification_Register.md) |
| 09 | [GitHub upload guide](documentation/09_GitHub_Upload_Guide.md) |
| 10 | [Installation, build and troubleshooting](documentation/10_Installation_and_Build.md) |
| 11 | [Capstone presentation outline](documentation/11_Presentation_Outline.md) |
| 12 | [How to explain the app (viva notes)](documentation/12_How_to_Explain_the_App.md) |

## 9. Disclaimer

This software assists payroll processing and TDS computation. Statutory compliance remains the responsibility of the employer and its tax adviser. The tax parameters for tax year 2026-27 were compiled from secondary sources. They **must be verified by a Chartered Accountant against the Income-tax Act, 2025 and the Finance Act, 2026** before the configuration is approved in the application.

## 10. Developer

**CA Chetana Shetty**, M.No. 158416, Batch No. 123, Goa.
Developed as part of the **ICAI AICA Level 2 Capstone Project**.

Licensed under the MIT Licence – see [LICENSE](LICENSE).
