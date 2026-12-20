# User Manual – Payroll Connect CA Application

For the Chartered Accountant's office. Screenshots in `docs/screenshots/ca_*.png` use synthetic data only.

## 0. Simple mode (the default)
The app opens in **Simple mode**. **Settings › General › Screen mode** switches to Full mode (applies the next time the app is opened). Both modes use the same data and the same tax engine; only the screens and controls differ.

| In Simple mode | What it means |
|---|---|
| No reasons asked | Edit any cell, TDS or declaration without typing a reason. The audit trail still records every change ("Edited in simple mode") |
| No approve / lock / reopen cycle | **Finalise** = compute TDS + approve in one click. A finalised month can still be edited: it returns to *Under review* and needs **Finalise** again. No new versions are created |
| TDS recalculated automatically | After every edit, and when a client file is imported |
| Declarations | **Save declaration** is enough. There is no Approve / Reject step |
| Delete | **Delete row**, **Delete month** (Payroll Review & TDS), **Delete employee** (Employee Master) |
| Excel template | **Download Excel template…** / **Import filled template…** on Payroll Review & TDS, when you prepare the month yourself |
| No key cards needed | Client files protected with a **file password** are opened with that password (asked once, can be remembered per client). The reply file uses the same password. If key cards were exchanged, keys are used |
| Kept in Simple mode | Tax Configuration approval (TDS stays blocked until you approve the year's rates), validation errors before Finalise, delete-client confirmation by typing the code |

**Monthly steps in Simple mode**
1. **Import Client Payroll › Open .payroll package…** › file password › Import. TDS is computed immediately.
2. **Payroll Review & TDS**: check the figures; edit any cell or use **Edit TDS**; then **Finalise**.
3. **Import Client Payroll › Export approved package…** › send the file to the client.
4. **Reports** for the salary sheet, TDS summary, payslips and bank file.

The sections below describe Full mode.

## 1. One-time set-up
1. Run **Payroll_CA.exe** and create the administrator account.
2. **Settings › Security keys › Export my CA key card**. Send the `.pckey` file to each client. It contains only public keys. Give the fingerprint to the client by phone.
3. *(Recommended)* For each client: **Settings › Register a client's key card**. Otherwise the client's key is registered automatically from its first package (trust on first use). Confirm the fingerprint shown in the import preview.
4. **Tax Configuration**: select each year, review every parameter against the official text, then **Approve selected…** with your remarks.
   - Until a year is approved, TDS cannot be computed for that year.
   - The fingerprint shown changes if anyone edits the file, and approval is then needed again.
5. Add users with the *reviewer* role for staff (Settings › Users & roles).

## 2. Screens
| Screen | Purpose |
|---|---|
| Dashboard | Client selector; month status; pending items; configuration alerts |
| Clients | Client register. Key status per client |
| Import Client Payroll | Open `.payroll` packages (verification + preview). Export `.approvedpayroll` packages. Package register |
| Historical Register | Import earlier months or your own working sheet (Excel / CSV / `.xls`) as history |
| Employee Master | View or edit employees and salary structures per client |
| Tax Declarations | Regime, previous employer, rent, 80C / 80CCD(1B) / 80D, other income, relief, expected incentives. Status and approval |
| Payroll Review & TDS | Compute TDS, anomalies, review summary, override, validate, approve, reopen |
| Annual Tax Computation | Employee computation, regime comparison, Excel/PDF export |
| Reports | Salary sheet, payslips, TDS summary, bank payout, reconciliation, register |
| Tax Configuration | View, approve or withdraw year configurations |
| Audit Trail / Backup / Settings / Help | As named |

## 3. Monthly procedure
1. **Import Client Payroll › Open .payroll package**. The preview shows:
   - verification: signature, sender key fingerprint and status (*new* / *match*), file hash;
   - totals; new, missing and resigned employees; salary revisions;
   - warnings: duplicate, revision of an earlier version, an approved month already existing, year-to-date history that will be stored.
   - A package signed with a **different key** from the registered one is refused. Confirm and import.
2. **Tax Declarations**: update the regime intimation and declarations, mark them *Verified* when proofs are checked, then **Approve**.
3. **Payroll Review & TDS**: the imported version opens automatically.
   - **Compute TDS**: annual projection, annual tax and monthly TDS for each employee using the approved configuration. The calculation version is shown in the banner. Flags appear in the *TDS flags* column (missing history, excess TDS, final period, no PAN, default regime, short deduction).
   - **Anomaly check**: rules plus the Isolation Forest model (when at least 40 historical employee-months exist). Every item has an explanation.
   - **Review summary**: a plain-language summary of the month and tax-planning alerts.
   - Edit any figure if needed. Each edit asks for a reason.
   - **Override TDS** where justified. A reason is mandatory, and the system figure is preserved. **Clear override** returns to the system figure.
   - **Validate**, then **Approve & lock**.
4. **Annual Tax Computation**: open an employee for the detailed computation; **Compare old vs new regime**; export to Excel or PDF for the employee file.
5. **Import Client Payroll › Export approved package…** Send the `.approvedpayroll` file to the client.
6. Corrections after approval: **Reopen** (reason mandatory). This creates a new version copied from the approved one. The approved version stays unchanged until the new version is approved, and then it is marked *superseded*.

## 4. Choosing computation settings (Settings › General, per client)
| Setting | Options | Note |
|---|---|---|
| Annual salary projection | Actual + current structure (default) / YTD average for irregular pay / declared expected incentives | Defaults never project incentives into future months |
| TDS on incentives | Spread over the remaining months (default) / full incremental tax in the month paid | Your existing workbook practice is the second option |
| TDS rounding | Nearest / up / down | The final month reconciles exactly |
| Proration | Per component (default, matches the client sheet) / prorate gross | |
| Earlier months not received | Assume first salary, TDS taken as deducted (default) / assume first salary, recover over remaining months / treat as nil | For a client taken on mid-year. The default gives monthly TDS = annual tax ÷ 12. Use "recover over remaining months" if no TDS was actually deducted for the earlier months |

## 5. Historical Register
- **CA Workings sheet**: choose your working `.xls`, select the *Workings* sheet, set "import up to FY month no.", then import.
  - Each month is stored as a historical lump-sum salary with incentives and TDS. The component split is not available in the sheet.
- **Monthly salary sheets for earlier months**: choose *Historical month*, confirm the mapping, then import.
- History supplied inside a client's first package is stored automatically for months you have not approved.
- **Undo an import**: select it in **Import history**, then **Delete this import…**. The months it created are deleted. Rows it wrote into an existing month are removed. Employees it created are deleted, unless they also appear in other months. For a client `.payroll` package, deleting the import also lets you import the same file again. In Full mode, a locked month must be reopened first.

## 6. Controls and audit
- Every change (masters, salary cells, declarations, overrides, approvals, configuration approvals, imports, exports, logins) is in the **Audit Trail** with old and new values and the reason.
- **Verify integrity** recomputes the hash chain. An alteration made outside the application is reported with the entry IDs.
- Backups are encrypted with a separate password. Restore needs the admin role. Purge keeps at least 8 years.

### Removing a client
- **Clients › Activate / deactivate** hides the client from every company selector. All its data is kept and it can be re-activated.
- **Clients › Delete permanently…** (admin role only) removes the client for good. The Client application has the same button in **Company Master**.
  1. Take a backup first (**Backup & Restore**). Salary and TDS records may have to be retained by law.
  2. Select the client, click **Delete permanently…**, confirm, then type the client's code and a reason.
- What is deleted: the company, its employees, salary structures and revisions, every payroll month and version, monthly TDS and annual computations, declarations, regime selections, previous-employer details, anomalies, approvals, package / import / export history, column mappings, computation settings, and the client's entries in the audit trail. The database is then compacted.
- What is **not** deleted: backup files (`.pcbak`) and reports or packages already exported to folders. They still contain the client's data; delete them yourself if required.
- The audit trail: the client's entries are removed and the hash chain is re-sealed over the remaining entries. One new entry records the deletion: client code, counts, reason, user, time, and the chain's previous head hash. It holds no names, PANs or amounts.
- The deletion is refused if **Verify integrity** already fails, so that an earlier alteration is not hidden by the re-seal.

## 7. Troubleshooting
| Message | Action |
|---|---|
| "Tax configuration … has not been approved" | Tax Configuration › Approve, after verification |
| "SECURITY: the package … is signed with a key that does not match" | Do not import. Contact the client; if the client has reinstalled, register its new key card |
| "Duplicate submission" | Already imported. Use the existing version |
| "Payroll is approved and locked" | Reopen with a reason to make changes |
| "Only an approved payroll can be exported to the client" | Approve first |
| "The client's public key is not registered" | Import at least one package from the client, or register its key card |
