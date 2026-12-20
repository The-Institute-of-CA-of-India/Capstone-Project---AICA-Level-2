# Software Requirements Specification – Payroll Connect

Version 1.0 · 15 December 2026 · Prepared by CA Chetana Shetty (M.No. 158416, Batch No. 123, Goa)

## 1. Introduction

### 1.1 Purpose
This document specifies the requirements of Payroll Connect. Payroll Connect is a two-application Windows system that a client (employer) and its Chartered Accountant use to:

- prepare the monthly payroll;
- review it;
- compute salary TDS;
- approve and exchange the payroll securely.

### 1.2 Scope
| In scope (Phase 1) | Out of scope (later phases) |
|---|---|
| Company and employee masters; salary structures with revision history | Automatic PF / ESI / PT / LWF computation |
| Monthly salary entry, proration, validation | Statutory returns (24Q, ECR, ESI, PT returns) |
| Excel / CSV import with column mapping | Form 16 / 12BA generation |
| Encrypted, signed client ↔ CA payroll packages | Bank API integration, e-mail transmission |
| Annual tax projection and monthly TDS (old and new regime), regime comparison | Cloud hosting, mobile apps |
| Year-wise statutory configuration with CA approval | Any use of an external AI service |
| AI-assisted review that runs locally | |
| Excel / PDF reports; payslips; bank payout statement | |
| Users, roles, encryption, audit trail, backups | |

### 1.3 Definitions
| Term | Meaning |
|---|---|
| FY / tax year | 1 April – 31 March. The code is `FY2025-26` under the 1961 Act and `TY2026-27` onwards under the Income-tax Act, 2025. |
| Run / version | One payroll of a company for one month. Corrections and reopenings create new versions, and earlier versions are kept. |
| Package | A `.payroll` file (client → CA) or an `.approvedpayroll` file (CA → client). Each is encrypted and signed. |
| Irregular pay | Incentives, commission, bonus and salary arrears. TDS on these is tracked separately. |
| Calculation version | `year_code / config version / file fingerprint` of the statutory configuration used. It is stored with every computation. |

## 2. Overall description

### 2.1 Users and roles
| Role | Permissions |
|---|---|
| admin | Everything, including user management, restore and purge |
| reviewer (CA staff) | View, edit, compute, override TDS, approve, reopen, export, view full PAN/bank, approve configuration |
| preparer (HR) | View, edit, compute, export, submit |
| viewer | Read-only |

### 2.2 Operating environment
- Windows 10/11, 64-bit, running as standalone executables. No Python installation is needed.
- One user at a time per installation. Data is kept in SQLite under `%LOCALAPPDATA%\PayrollConnect\<app>`.
- No network access is needed. Files are exchanged through the user's own channel (e-mail, portal, USB).

### 2.3 Constraints
- Money is handled in decimal arithmetic only. All tax and TDS is computed by deterministic code. A language model is never used for tax.
- No statutory rate is hard-coded. Rates are read from the version-controlled JSON configuration and must be approved by the CA.
- Confidential data (PAN, bank account) is encrypted at rest and masked on screens. Payroll data is never sent to external services.

## 3. Functional requirements

### 3.1 Client application
| ID | Requirement | Implemented in |
|---|---|---|
| C-01 | Maintain company master: name, address, PAN, TAN, FY, contact, email, mobile, frequency, logo | `ui_common/pages_master.py` (CompaniesPage), `repository.save_company` |
| C-02 | Add, edit, search, import and deactivate employees. The code is unique per company. Resigned or inactive employees are kept | EmployeesPage, `save_employee` (duplicate check), `deactivate_employee` |
| C-03 | Salary structure with effective month and reason. Revisions are kept | `save_structure`, `salary_structure_revisions` |
| C-04 | Select FY and month. Pre-fill from the master and the previous month | `payroll_service.prepare_run` / `populate_from_master` |
| C-05 | Spreadsheet-style entry of attendance, earnings and deductions (PF, VPF, ESI, LWF, PT entered manually) | PayrollPage grid |
| C-06 | Earned component = fixed × paid days ÷ month days. Configurable per component, gross method and rounding | `core/payroll_engine.py` |
| C-07 | Authorised adjustments need a reason | Reason prompt on CA edits and reopened runs; `adjustment_reason` |
| C-08 | Validation before submission (duplicates, PAN, dates, paid days, resigned, negative or high amounts, fixed-gross mismatch, % change, new or missing employees, bank/IFSC, zero salary) | `core/validators.py` |
| C-09 | Excel / CSV import with suggested and confirmed column mapping, remembered per company | ExcelImportPage, `core/column_mapping.py` |
| C-10 | Submit an encrypted, signed `.payroll` file with the naming `CODE_FY_Month_Payroll_Vnn` | `exchange_service.client_submit` |
| C-11 | Import the `.approvedpayroll` file. Verify the signature and lock the result | `client_import_approved` |
| C-12 | Reports: salary sheet, payslips, bank payout, register, reconciliation | ReportsPage |
| C-13 | Encrypted backup and restore | BackupPage, `backup_service` |

### 3.2 CA application
| ID | Requirement | Implemented in |
|---|---|---|
| A-01 | Multiple clients, with data kept separate by company. Overlapping employee codes are allowed across clients | company-scoped tables, UNIQUE(company_id, emp_code) |
| A-02 | Import client packages. Verify signature, key, hash and duplicates. Preview differences | `ca_preview` / `ca_import`, ClientPackagesPage |
| A-03 | Import Excel / CSV / historical working sheets | ExcelImportPage ("Historical Register") |
| A-04 | Tax declarations: regime, previous employer, HRA rent, 80C / 80CCD(1B) / 80D, other income, relief. Status and approval | DeclarationsPage |
| A-05 | Annual projection from actual history, monthly TDS, split between normal and incentive TDS | `core/tds_engine.py` |
| A-06 | Old vs new regime comparison | `compare_regimes`, TaxComputationPage |
| A-07 | TDS override with a mandatory reason. The system value is kept | `override_tds` |
| A-08 | Approve and lock. Reopen with a reason as a new version. Approved runs are never overwritten | `approve_run`, `reopen_run` |
| A-09 | Export an `.approvedpayroll` package encrypted for the client | `ca_export_approved` |
| A-10 | Statutory configuration per year. View, approve or withdraw. Computation is blocked if not approved | TaxConfigPage, `TaxConfigRegistry.require_approved` |
| A-11 | Audit trail with search, CSV export and integrity verification | AuditPage, `database/audit.py` |
| A-12 | Reports: tax computation (Excel/PDF), TDS summary, salary sheet, payslips, register, reconciliation | ReportsPage, TaxComputationPage |

### 3.3 AI-assisted features (local)
| ID | Requirement | Implementation |
|---|---|---|
| AI-01 | Anomaly detection with an explanation for each flag | Rules (salary jump, incentive multiple, TDS swing, deductions, net change, inactive paid, duplicate PAN/bank) plus Isolation Forest when there are at least 40 historical employee-months. The explanation shows the robust z-score of the top features |
| AI-02 | Intelligent column mapping | Synonym dictionary, token Jaccard and sequence similarity, and group-heading disambiguation (FIXED vs EARNED). Confidence and reason are shown, and the user confirms |
| AI-03 | Review summary | Template text built from computed facts (no generative model) |
| AI-04 | Tax-planning alerts | Rule-based, with severity: no regime intimation (default applied); surcharge applicable or within 10% of its threshold; income within ₹50,000 of the rebate limit; old-regime deductions still provisional; excess TDS; significant short deduction; mid-year joiner without previous-employer details; projected tax changed sharply from the last computation |

## 4. Non-functional requirements
| Area | Requirement |
|---|---|
| Accuracy | Rupee rounding as configured; tax rounded to ₹10; TDS reconciles to the annual tax in the final period |
| Security | scrypt password hashes; AES-256-GCM field and package encryption; Ed25519 signatures; lockout after 5 failed logins; idle lock (default 10 minutes); hash-chained audit trail |
| Integrity | Transactions for multi-row writes; foreign keys on; SQLite `secure_delete`; WAL journal |
| Traceability | Every write is audited with user, time, old and new values, and reason. Computations store their calculation version |
| Usability | Navy / white / teal theme; editable cells highlighted; Indian number format; confirmations for irreversible actions |
| Portability | PyInstaller one-folder build. Data is kept outside the program folder |
| Retention | Purge allowed only for data older than at least 8 years, and only by the admin role |

## 5. Assumptions and open points
1. The statutory parameters for TY 2026-27 were compiled from secondary reports of Budget 2026. Every section reference marked "to be verified" must be confirmed by the CA. See [08_Tax_Rule_Verification_Register.md](08_Tax_Rule_Verification_Register.md).
2. HRA exemption, house-property loss and Chapter VI-A deductions are taken as declared. Collecting and verifying proofs is a manual CA process, recorded through the declaration status.
3. Perquisite valuation is not computed. The taxable value is entered.
4. Relief under s.89 is entered as an amount. Form 10E is not prepared.
5. The previous-employer salary is taken as declared (Form 12B equivalent).
6. Marginal relief on the new-regime rebate is implemented as tax limited to income above ₹12 lakh, following the Finance Act, 2025 provision. This must be confirmed for TY 2026-27.
