# User Manual – Payroll Connect Client Application

For the employer's HR or accounts team. Screenshots in `docs/screenshots/client_*.png` use synthetic data only.

## 0. Simple mode (the default)
The app opens in **Simple mode**. **Settings › General › Screen mode** switches to Full mode; the change applies the next time the app is opened. Both modes use the same data and the same calculations.

| In Simple mode | What it means |
|---|---|
| No reasons asked | Edit any figure directly. The change is still written to the audit trail in the background ("Edited in simple mode") |
| Nothing is locked | A month already sent to the CA, or received back from the CA, can still be edited. It simply becomes a *Draft* again; send it again when ready |
| Delete freely | **Delete row** (one employee from a month), **Delete month**, **Delete employee** (Employee Master). Each asks Yes / No once |
| Excel template | **Monthly Salary › Download Excel template…** gives a ready workbook for the month with your employees and their fixed salary already filled in. Change the figures, save, then **Import filled template…**. No column-mapping screen |
| No key cards needed | **Submit Payroll to CA** protects the file with a **file password** you agree with your CA (asked once, can be remembered). Tell the CA the password by phone, not in the same e-mail. If key cards were exchanged, keys are used instead |
| Fewer screens | The Audit Trail screen is hidden (logging continues) |

**Monthly steps in Simple mode**
1. **Monthly Salary**: choose the month, click **Prepare / open month** – or fill the Excel template and click **Import filled template…**.
2. Edit any cell (paid days, incentives, deductions). Use **Check for errors** if you wish.
3. **Submit Payroll to CA** › select the month › **Submit selected to CA…** › enter the file password the first time.
4. When the CA's file comes back: **Import Approved Payroll** › open the `.approvedpayroll` file (same password).
5. **Reports**: payslips, bank payout file, salary sheet.

The sections below describe Full mode, which adds versions, approvals, locking and reasons.

## 1. First start
1. Run **Payroll_Client.exe**.
2. Create the administrator account (username, full name, password of at least 8 characters with letters and digits).
   - The password also unlocks the encryption key for PAN and bank numbers.
   - **If it is forgotten, the encrypted fields cannot be recovered.** Create a second admin user as a fallback (Settings › Users & roles).
3. *(Optional, stronger security)* **Settings › Security keys › Import CA key card** – choose the `.pckey` file received from your CA. Confirm the fingerprint with the CA by phone before accepting. Without it, files are protected with a file password.
4. *(Optional)* **Settings › General › Load synthetic demo data** for training.

## 2. Screens
| Screen | What you do there |
|---|---|
| Dashboard | Choose the company. See employee count, current month status, gross / TDS / net and recent versions |
| Company Master | Company name, address, PAN, TAN, contact, logo (used on reports). **Activate / deactivate** hides a company and keeps its data. **Delete permanently…** (admin only) removes the company and all its data; see §6 of the CA manual for what is and is not deleted |
| Employee Master | Add or edit employees, resign or deactivate (history is kept), **Revise salary structure** (effective month + reason). PAN and bank numbers are masked |
| Monthly Salary | Prepare the month, enter variable items, validate |
| Import from Excel | Import an employee master or your existing salary sheet (.xlsx / .xls / .csv) |
| Submit Payroll to CA | Create the encrypted `.payroll` file |
| Import Approved Payroll | Load the CA's `.approvedpayroll` file |
| Reports | Salary sheet, payslips, TDS summary, bank payout, reconciliation, annual register |
| Backup & Restore | Password-encrypted backups |
| Audit Trail | Who changed what and when. *Verify integrity* |
| Settings | Keys, users, session-lock time, computation settings, demo data |

## 3. Monthly procedure
1. **Monthly Salary**: choose the financial year and month, then **Prepare / open month**.
   - Each employee working in the month is added. Fixed salary comes from the salary structure, or else the previous month.
   - Paid days are set automatically for joiners and leavers in the month.
   - PF, PT and NPS come from the structure. VPF, ESI, LWF and loan recovery are carried from the previous month.
2. Enter the variable items in the **yellow cells**: paid days, incentives, commission, bonus, arrears, holiday payment, subsistence, overtime, deductions.
   - Earned components, gross, deductions and net are recalculated immediately.
   - TDS columns stay blank: TDS is computed by your CA.
3. **Validate**. Fix every **error** (red). Review **warnings** (amber), for example a missing PAN, a large change from last month, or a resigned employee being paid. A clean validation sets the status to *Validated*.
4. **Submit Payroll to CA**: select the version, then **Submit selected to CA…**, and choose a folder.
   - A file such as `BSPL_2026-27_November_Payroll_V01.payroll` is created.
   - Send it to your CA by your usual channel. It cannot be opened without the CA's private key.
   - The submitted version is frozen. A correction made later in Monthly Salary creates **version 2**, which you submit again. The CA keeps both.
5. When the CA returns the approved file, open **Import Approved Payroll**.
   - The CA's signature is verified, and the payroll appears as *Approved (from CA)*, locked.
6. **Reports**: payslips (PDF), bank payout (Generic Excel / NEFT CSV / same-bank CSV), salary sheet in your usual column layout.
   - Choose *Full PAN / bank numbers* only when the report is for the bank or for statutory use, and store it securely.

## 4. Importing from Excel
1. **Choose file…**, then select the sheet.
   - The header row and the month (e.g. sheet "Nov 26") are detected.
   - The preview masks PAN and bank numbers.
2. Choose **Import as**: monthly salary, historical month (already paid, used as TDS history by the CA), or employee master only.
3. **Map columns & import**.
   - Each column shows a suggested field, a confidence and the reason. Low-confidence rows are highlighted.
   - "Basic" under *FIXED SALARY* and "Basic" under *EARNED SALARY* are told apart.
   - Correct any mapping and confirm. The mapping is remembered for the company.
4. Read the import result.
   - Rows without an employee code are skipped and counted.
   - Excel error cells (#N/A) are read as blank and reported.
   - Any difference between the sheet's earned gross and the recomputed figure is listed.
5. To undo an import, select it in **Import history** and click **Delete this import…**. The confirmation lists exactly what will go:
   - a month the import created is deleted;
   - if the import went into a month that already existed, only the rows it wrote are removed;
   - employees it created are removed, unless they also appear in other months. Employees that existed before are not changed back.

   Then import the corrected file. For imports made before 16 December 2026, the app works out what the import created from its time and file name, and says so in the confirmation. Check the list before clicking Yes.

## 5. Good practice
- Never e-mail an unencrypted salary sheet. Send only `.payroll` files.
- Take an encrypted backup after each approved month and keep the backup password separately.
- The session locks after 10 minutes of inactivity. Change this in Settings.
- PF, ESI, PT and LWF are **not computed** in this version. Enter them as computed by your statutory adviser.

## 6. Troubleshooting
| Message | Meaning / action |
|---|---|
| "Import the CA's key card (Settings), or protect the file with a password…" | Enter a file password when asked, or import the CA key card |
| "Wrong file password, or the file has been altered" | Check the password with the sender. If it is right, ask for the file again |
| "Resolve validation errors before submitting" | Monthly Salary › Validate, then fix the red items |
| "This approved payroll file has already been imported" | Duplicate. Nothing to do |
| "Signature verification failed" / "not from the expected sender" | The file was altered or did not come from your CA. Do not use it; contact the CA |
| Forgot password | Another admin can reset it (Settings › Users). The encrypted data stays readable because the key is re-wrapped |
