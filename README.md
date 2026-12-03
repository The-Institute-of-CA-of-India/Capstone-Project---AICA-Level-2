# GSTR-9 Table 8A / GSTR-8A vs Tally Prime Purchase Register – Reconciliation

A local web application (http://localhost:8501) that reconciles the **GSTR-9 Table 8A / GSTR-8A**
download from the GST Portal against the **Purchase Register exported from Tally Prime**, with
manual matching and a formatted Excel reconciliation workbook. Everything runs and is stored on
your own computer.

**Version 2 uses the same reconciliation engine as the proven browser tool**
(*GST Purchase Reconciliation – Tally ⇄ GSTR-8A*), ported line by line to Python. It has the same
header recognition, the same Tally ledger-wise taxable value, matching levels L1–L6, statuses, paise
arithmetic and Excel-style rounding, so **the same files give the same result in both tools**.
Automated differential tests run both engines side by side and compare every line (section 10).

---

## 1. Installation – choose one

### A. Windows `.exe` (no Python needed on the user's PC)

1. Build it once (see section 6), or download the build from GitHub Actions.
2. Unzip `GSTR9_8A_Reconciliation_Windows.zip` anywhere, e.g. `C:\GSTR9Recon\`.
3. Double-click **`GSTR9_8A_Reconciliation.exe`**. **No black console window appears.** The tool
   runs in the background and your browser opens http://localhost:8501 by itself (this takes a few
   seconds). Double-clicking it again while it runs only opens the browser.
   * **To stop it:** click **⏻ Close the tool** at the bottom of the sidebar (your work is saved first).
   * The tool also **stops by itself 30 minutes after the last browser tab of the tool was closed**.
   * In an emergency, double-click **`Stop_GSTR9_Tool.bat`** next to the .exe.
   * Messages that used to appear in the console are written to `GST_Reconciliation\Logs\launcher.log`.
     A start-up error is shown in a Windows message box.
   * For troubleshooting, build a version with the console using `build_exe.bat console`.
4. Windows SmartScreen may warn about an unsigned app: click *More info → Run anyway*.

The GST Portal automation uses the **Microsoft Edge** browser already installed on Windows
(or Google Chrome), so no extra browser download is needed.

### B. Run from source (Python 3.11+)

Windows: double-click **`startup.bat`**. The first run creates a virtual environment and
installs packages.
macOS/Linux: `./start.sh`
Manual: `pip install -r requirements.txt`, then `python launcher.py` (or `streamlit run app.py`).

---

## 2. Workflow

| Step | Where | What you do |
|---|---|---|
| 1 | Sidebar | Select the client (add clients under **Client Management**, with their GST Portal User ID and, optionally, password) |
| 2 | Sidebar | Select the financial year |
| 3–4 | GST Portal Download | Click **START AUTOMATIC TABLE 8A DOWNLOAD** and type the **CAPTCHA** (and OTP) when asked |
| 5 | Purchase Register Upload | Upload the Tally Purchase Register (XLS/XLSX/CSV, several files allowed) |
| 6 | Both pages | Check the auto-detected column mapping, then **Validate and use** (Table 8A is loaded automatically) |
| 7 | Reconciliation | **START RECONCILIATION** (tolerances can be adjusted per run) |
| 8 | Dashboard / Reconciliation | Review the KPIs, charts and invoice-level results |
| 9 | Reports | **Generate Excel report**, then **Download** |

The Dashboard's workflow steps are buttons: click one to open its page.

### Automatic Table 8A download – what happens

1. Opens www.gst.gov.in in a browser window → **Login** → fills User ID and password.
2. **Pauses and asks you** to type the CAPTCHA, click LOGIN and enter the OTP. It continues
   by itself as soon as you are logged in.
3. Services → Returns → **Annual Return** → selects the **financial year** → **SEARCH**.
4. GSTR-9 tile → **PREPARE-ONLINE** → Nil return question: **NO** → **NEXT**.
5. **DOWNLOAD TABLE 8A DOCUMENT DETAILS** → accepts the portal's confirmation pop-up →
   captures the ZIP → verifies → unzips → loads the Excel into the tool (STEP 6 is filled in).
   **Window switching (Windows):** when the download starts, the tool's own window is **minimised** and
   the GST Portal window opens **maximised in front**. You no longer have to find it in the taskbar;
   type the CAPTCHA (and OTP) straight away. When the download is finished, or the run pauses or stops,
   the tool's window comes **back maximised in front** by itself. Untick *Minimise this tool while the
   GST Portal window is open…* under *Settings → GST Portal* to switch this off.
6. **Then it continues by itself:**
   * the portal browser window is **closed**, so you are back in the tool,
   * the Tally Purchase Register is loaded, with your saved choices or otherwise the latest file in the
     client folder,
   * the **reconciliation runs**, with your saved manual work re-applied,
   * the **Dashboard** opens with the results.

   If no Tally file has been uploaded yet, the tool opens the Purchase Register page instead. Upload
   the file and click **▶ START RECONCILIATION now**. The same happens after *From my Downloads folder*
   or *Upload file*. To keep the portal window open, untick the option under *Settings → GST Portal*.
6. If the portal first **generates** the file ("request accepted, try after some time"), the
   tool shows the portal's message and a screenshot. Use **Click DOWNLOAD again now**, or
   **Keep trying every 2 min**: it clicks again and picks up the "Click here to download –
   File 1" link when it appears.

Never clicked: PREPARE OFFLINE, INITIATE-FILING (GSTR-9C), COMPUTE LIABILITIES, any File /
Submit / DSC / EVC button, or "Yes" on the Nil return question.

If a step can't be found (the portal changed, or a pop-up is open), it pauses and tells you
which step. Do that step in the browser, then click **"I did it – continue"**, or click
**Retry**. If you click the download yourself, use **"capture it"**. The tool never answers
"Yes" to the Nil return question and never files or submits anything.

**Other ways to bring Table 8A in:**
* **From my Downloads folder:** if you downloaded Table 8A in your own browser, pick the
  ZIP/Excel from your Downloads folder. It is copied, unzipped and loaded.
* **Upload file:** browse to the ZIP/Excel anywhere on your PC.

**Journal Register (optional).** If some purchases or expenses are booked as **Journal vouchers** in
Tally (rent, professional fees, transport / RCM bills, adjustments), open *Purchase Register Upload →
📓 Journal Register* and upload the Journal Register too. Export it in the same ledger-wise (columnar)
way as the Purchase Register, with GSTIN/UIN and the voucher reference (supplier's bill no. and date).
* Journal entries are reconciled **together with** the Purchase Register entries. They are marked
  **JOURNAL** on screen and *[Tally Journal voucher]* in the report.
* In a journal, the **party / creditor ledger is also an amount column**. The tool recognises it and
  keeps it out of the taxable value: by its credit sign (negative / "Cr"), or because it balances the
  entry (= expense + GST − TDS). *How the journal ledger columns were read* shows the decision for each
  column. Columns that can't be decided from the amounts (entries without GST) are flagged for you to
  check in Column mapping.
* The **reference number and date** are used as the supplier's invoice number and date.
* Entries **without GSTIN and without GST** (depreciation, salary, provisions) are not purchases. They
  are left out and listed in *Data Validation*. Tick *Also take journal entries without GSTIN and GST*
  to include them.
* Journal files are included in Save / Resume, the backup file, and the automatic run after a
  Table 8A download.

**Exporting from Tally Prime:** *Display More Reports → Account Books → Purchase Register*,
choose the period, set *Show Voucher-wise* / column details as needed, then
*Export → Excel (Spreadsheet)*. Ledger-wise columns such as `Input CGST @9%` and
`Input CGST @6%` are added together automatically.
The supplier's bill number is recognised under any of these headings: *Supplier Invoice No.*,
*Supplier Inv. No.*, *Voucher Ref. No.*, *Ref. No.*, *Bill No.*, *Party Invoice No.*, or a
combined *Supplier Invoice No. & Date* (split automatically). If none exists, the
*Voucher No.* is used and a note is shown. You can always pick a different column in the
mapping panel.

---

**Debit Note and Credit Note Registers (optional).** On the same page, tabs **📕 Debit Note Register**
and **📗 Credit Note Register**: upload the registers exported from Tally Prime (ledger-wise, with
GSTIN/UIN and Voucher No.). Each note is checked against the GSTR-8A download. The invoice
reconciliation is **not** changed.

* **Is the party's GSTIN in 8A?** This is answered for every note, from the B2B invoices and the
  supplier notes. The answer also shows the number of 8A invoices and the taxable value for that GSTIN.
* **Did the supplier report the note?** The 8A sheet **CDNR** holds the credit and debit notes your
  suppliers filed:
  * a debit note you issue to a supplier (purchase return, rate difference) appears as the supplier's
    **credit note**;
  * a supplier's debit note booked as a Credit Note voucher appears as a **debit note**.
  Notes are matched on the note number first, then on taxable value + tax (within the taxable
  tolerance), taking the nearest date.
* **Statuses:**
  * MATCHED IN 8A – note number / amount
  * IN 8A WITH AMOUNT DIFFERENCE
  * NOT IN 8A – supplier GSTIN is in 8A
  * NOT IN 8A – GSTIN not in 8A
  * WITHOUT GST (TDS, discount) – not expected in 8A
  * SALES SIDE (customer note: SALE / OUTPUT ledgers) – not expected in 8A
  * ONLY IN 8A (supplier's note not booked in Tally)
* **Columns:** every amount ledger (PURCHASE, SALE, RENT, Discount …) counts as value. A tax column
  must say GST/tax, so "CENTRAL SALE" is a sales ledger, not CGST. Registers without a voucher-number
  column are accepted, and amounts are compared without sign.
* **Where to see the results:** the Dashboard line *Debit / Credit Notes vs 8A*, the tab **Debit /
  Credit Notes** (filter by status or "GSTIN in 8A only"), and the Excel sheet **Debit-Credit Notes**
  plus a block on the *Summary* sheet. After an automatic 8A download the note registers in the
  client folder are checked by themselves.

## 3. Review & manual matching (same as the browser tool)

**On the Dashboard / Reconciliation page,** the lines are grouped in tabs: All Reconciled
Invoices, Exact Matches, Invoice Format Matches, Tax Differences, Partially Matched, Only in Tally,
Only in GSTR-8A, Duplicate Invoices, Ambiguous Matches and RCM Invoices (8A). You can filter by
search text, supplier or review state.

Click any line to see both invoices side by side, the differences, and *why* they were (or were not)
matched. From there you can:
* mark the line **reviewed** and add **remarks**,
* **❌ Unmatch** an automatic or manual match. The pair is then blocked from auto-matching; allow it
  again under *Manual Matching → Audit trail*.
* **✅ Confirm** a suggested match (for example fuzzy or partially matched),
* resolve an **Ambiguous** or **Duplicate** line, or a 💡 hint, by clicking **Link** next to the
  right candidate,
* **🔗 Find match manually…**, which opens Manual Matching on that invoice.

**RCM Invoices (8A) tab: confirming RCM is recorded in Tally**
* After checking an RCM invoice in Tally, tick **✓ RCM recorded in Tally** on its row. It is saved
  immediately and added to **B. RCM recorded in Tally**; **A − B** shows what is still unconfirmed.
* If Tally holds a different amount, type it in **Tally RCM amount ₹**. This confirms the invoice too,
  and B uses that amount, split over IGST / CGST / SGST as in 8A.
* Use **All / Pending / Confirmed** to filter the list, and **✅ Confirm all shown** to confirm all
  pending invoices in view.
* *"Tally voucher has no taxable value"* means no purchase / expense amount was found on that voucher.
  If your RCM expense ledger has "RCM" or "Reverse" in its name, that column is treated as an RCM tax
  column, not as taxable value. Fix it under *Purchase Register Upload → Column mapping*: remove the
  column from *RCM tax ledger column(s)* and add it to *Taxable Value*.

**🔗 Manual Matching page**
1. Choose **Tally** or **GSTR-8A**, and optionally tick *include matched*. **Click an invoice in the
   list to select it.** Search by invoice number in any format (`INV-000123` finds `INV123`,
   `ABC/001/2025-26` finds `ABC001202526`), by amount (within ₹1), or by GSTIN / supplier name. Use
   **‹ Prev / Next ›** to step through.
2. On the right, the selected invoice is shown with ranked candidates of the same GSTIN. Type or paste
   in **Find in GSTR-8A / Tally** to search all suppliers, or click **Use Tally ref**. Tick *show other
   GSTINs* or *include already matched* to widen the list. If the supplier has no open invoice on the
   other side, the tool automatically shows invoices with the same number (any supplier), or else the
   closest invoices, clearly labelled.
3. Click **Link** next to a candidate for a 1-to-1 match, or tick several and click **Link selected**
   for a **split / consolidated** match (needs approval). Linking a different GSTIN, or an invoice that
   is already matched, opens a confirmation pop-up. After linking, the next open invoice is selected
   automatically.
4. **📜 Audit trail** lists active manual links (*Remove*), blocked automatic matches (*Allow again*)
   and every manual action.

Manual work is **saved automatically per client and financial year**. It is re-applied each time you
reconcile the same files: manual links first, and blocked pairs are never auto-matched again. It is
exported to the *Manual Adjustments* and *Manual Lines* sheets.

## 3a. Saving your work and resuming later

* **💾 Save work** (sidebar, on every page) saves, for the selected client and FY:
  * the Tally and GSTR-8A files used,
  * the worksheet, header row and column mapping,
  * the matching rules,
  * all manual work: links, unmatches, confirmations, review marks, remarks and RCM amounts.
* The tool also **saves automatically** after every reconciliation and every manual action. The sidebar
  shows *✓ Saved dd-mm-yyyy hh:mm*.
* **Next time:** log in and select the client and FY. The Dashboard shows **💾 Saved work found**.
  Click **▶ Resume** to reload the same files and settings, re-run the reconciliation and re-apply all
  manual work. You continue exactly where you stopped.
* **Backup file** (Dashboard → *Backup file*): **Prepare / Download backup file** gives one
  `.gstrecon.json` file with both source files and all your work. **Open saved work** restores it,
  even on another computer: add the same client (GSTIN) and FY there first. The file contains client
  financial data, so keep it as safely as the Excel files.

## 4. How matching works (identical to the browser tool)

**Reading the files**
* **GSTR-8A / Table 8A from the portal:** the invoice table is read from the **B2B** sheet. The two-row
  merged headings are understood. IGST, CGST and SGST come from the *Tax amount* block; the second
  block (*Actual ITC amount considered…*) is ignored. The portal's wrong sheet size is ignored, and
  every row is read.
* **Tally Prime Purchase Register (ledger-wise, as exported):** company title rows and the *Grand
  Total* line are handled (the total line is excluded and reported). With no "Taxable Value" column,
  **taxable value = the sum of every purchase / expense ledger column** (PURCHASE, Labour Charges,
  Consumables…). Tax ledgers are added up by head (INPUT CGST (9%) + INPUT CGST 2.5%). Round-off,
  TDS and Gross Total are never part of taxable value, and each row is checked: *Gross Total =
  taxable + GST − TDS ± round-off*.
* Supplier Invoice No. is preferred over Voucher No. Every mapping can be changed, and column totals
  are shown so you can tie back to the Tally report.

| Step | Rule |
|---|---|
| Supplier key | **GSTIN is mandatory**; invoices are compared only within the same GSTIN. Records with a blank GSTIN or blank invoice number are never auto-matched. |
| L1 – Exact | Invoice numbers identical after trimming spaces. |
| L2 – Normalised | Case, separators and leading zeros of each numeric part ignored (`INV-000123 = INV123`, `ABC/123 = ABC-123`). Separated numeric parts keep a boundary (`2025/1 ≠ 202/51`). |
| L3 – Numeric | Same numeric portion (FY suffix optionally ignored), compatible letters (`INV/001` never = `ABC/001`), taxable and total tax within tolerance, dates within the validation window (7 days). |
| L4 – Fuzzy | Invoice numbers ≥ 80 % similar **and** taxable value, IGST, CGST, SGST and date agree. Shown as *Partially Matched* until confirmed. |
| L5 – Number + date | Same numeric portion and dates within the window, but amounts differ. Shown as *Matched with Tax Difference*. |
| L6 – Amounts + date | Number typed differently, but every amount and the date agree (never with different letter prefixes). Shown as *Partially Matched* until confirmed. |
| Ambiguity | A pair is only created when exactly one invoice faces exactly one invoice. Anything else becomes **Ambiguous Match** for you to choose. |
| Duplicates | Same GSTIN + normalised invoice number inside one file. Never merged or auto-matched; marked **Duplicate Invoice**. |
| Hints | Unmatched invoices get 💡 possible-match hints (same number / same amount, or a different GSTIN). These are never matched automatically. |
| RCM | Reverse-charge invoices (8A *Supply Attract Reverse Charge = Y*) are judged on taxable value only and listed in the RCM tab and sheet. |

**Statuses:** Exact Match · Matched with Invoice Format Difference · Matched with Tax Difference ·
Partially Matched · Only in Tally · Only in GSTR-8A · Duplicate Invoice · Ambiguous Match.
Differences are always **Tally − GSTR-8A**, and every record appears in exactly one line.

Default tolerance is ₹1.00 per head (taxable, IGST, CGST, SGST). All rules can be changed under
*Reconciliation → Matching rules* (for one run) or *Settings → Matching rules* (defaults).

## 5. Excel report

The same worksheets as the browser tool: **Summary** (counts and taxable values by status, financial
summary with formulas, RCM tax-payable reconciliation A / B / C, settings used) · All Reconciliation ·
Exact Matches · Invoice Format Matches · Tax Differences · Partially Matched · Only in Tally ·
Only in GSTR-8A · Duplicates · Ambiguous Matches · RCM Invoices · Manual Adjustments (audit trail) ·
Accepted Differences · Debit-Credit Notes · Manual Lines · Data Validation.

**Revised difference after your confirmations** (Dashboard and *Summary* sheet), per head (taxable,
IGST, CGST, SGST, total tax):

| Line | Meaning |
|---|---|
| A. Total difference | Tally − GSTR-8A over all lines (unchanged by manual work) |
| B. Less: accepted by you | differences on matched lines you **✅ Confirmed**, linked manually or ticked **Mark as reviewed** (also the RCM tab) |
| C. Revised difference | A − B, what is still to be explained, split into matched lines not yet confirmed, only in Tally, only in GSTR-8A, duplicates / ambiguous / other |

So when you confirm a *Tax Difference* line, its taxable and tax difference move from C to B straight
away. The **Accepted Differences** sheet lists those lines with your remarks. To undo, untick *Mark as
reviewed* or *Unmatch* the line.

Every sheet has bold headings, borders, Excel date and number formats, AutoFilter, colour-coded
statuses, differences beyond tolerance in red, and a TOTAL row using `SUBTOTAL`, which follows the
filters. Existing reports are never overwritten without confirmation.

## 6. Security

* A **master password** (asked at start-up) encrypts stored GST Portal passwords: Fernet,
  key from PBKDF2-SHA256 with 600,000 iterations. The master password itself is never stored.
  If the `cryptography` library cannot load on a PC, a built-in pure-Python Fernet-compatible
  engine is used automatically (same data format; shown under Settings → Security).
* Passwords, OTPs and CAPTCHAs are never shown or logged. Log lines are automatically redacted.
* **Logout** clears the key from memory and closes the portal browser.
* *Client Management → Clear client data* deletes a client's files after typed confirmation.
* The audit log (Settings → Audit log) records logins, downloads, uploads, runs and reports.
* No client data is sent anywhere except the official GST Portal session you start yourself.
* Bulk client import reads the spreadsheet in memory only. Passwords in it are migrated into
  the vault only after you tick the verification box. Afterwards, delete the original sheet.

**GST Portal automation limits (by design):** CAPTCHA and OTP are always entered by you. The
tool never files, submits or signs GSTR-9 (such buttons are blocked). A download is reported
as successful only after the file is saved and verified on disk. Page locators are editable
under **Settings → GST Portal**, because the portal layout changes. When an element is not
found, the tool pauses and asks you to do that step in the browser.

---

## 6a. Licensing (7-day trial, then yearly licence keys)

**What your clients see**
* **7-day free trial** from the first run, with the days left shown in the sidebar.
* **Licence contact**, shown in the sidebar during the trial, on the lock screen and under *Settings →
  Licence*: **PRADYUT MEYUR** · Phone **9831802787** · E-mail **gdascoca@yahoo.co.in**. To change it,
  edit `CONTACT` at the top of `gstrecon/licensing.py` and rebuild the `.exe`.
* After the trial, the tool **locks** and shows the PC's **Machine ID** with your name and contact. The
  client sends you the Machine ID, pastes the key you send, and clicks **Activate licence**.
* A key works **only on that PC** and **until its expiry date**. From 30 days before expiry the sidebar
  shows a renewal reminder. After expiry the tool locks until a renewal key is entered (Settings →
  Licence, or the lock screen). Client data and saved work are never affected.
* Protection: keys are digitally signed (Ed25519), so they cannot be forged or edited. The trial
  start is also kept outside the data folder (user profile and Windows registry), so reinstalling or
  deleting data does not restart the trial. Setting the PC clock back is detected.

**What you do (vendor), with `license_admin\license_manager.bat`**
1. **Once:** choose **1 – First-time setup**. Enter your firm name and phone / e-mail. This creates
   `license_admin\private_key.txt`: **keep it secret and back it up**, because you need it for every
   future key. It also creates `gstrecon\license_config.json`, which is built into the .exe.
2. Run `build_exe.bat`. The .exe now has the trial and licence check.
3. **Issue / renew:** choose **2**, enter the client's Machine ID (or `*` for any PC), name and years
   (default 1). Send the `GST9-…` key to the client. **Renewal adds 1 year from the current expiry
   date**, so renewing early loses no days. Every key is logged in `license_admin\issued_licences.csv`
   and saved in `license_admin\keys\`.
4. **Never give the `license_admin` folder to clients.** Give them only the built .exe zip.

Without `license_config.json` (before setup), the tool runs without restrictions (developer mode).

## 7. Building the Windows `.exe`

On any Windows PC with Python 3.11+ (needed only for building):

```bat
build_exe.bat            REM folder build + zip (recommended – starts fast)
build_exe.bat onefile    REM single GSTR9_8A_Reconciliation.exe (slower start)
```

The script installs the requirements, runs the tests, then runs PyInstaller with
`gstr9_recon.spec`. Output goes to `dist\`. Copy `dist\GSTR9_8A_Reconciliation_Windows.zip`
to any Windows 10/11 PC; Python is not required there.

**Without a Windows build PC:** push this folder to a GitHub repository and run the
**Build Windows EXE** workflow (`.github/workflows/build-windows-exe.yml`) from the
*Actions* tab. It tests, builds, smoke-tests the `.exe` and uploads the zip.

The unpacked app is about 500 MB (mostly the browser-automation driver and data libraries).

---

### Uploading the built .exe to GitHub in parts (website limit 25 MB per file)
1. Run `build_exe.bat`. It creates `dist\GSTR9_8A_Reconciliation_Windows.zip`.
2. Double-click `Split_For_GitHub.bat`. The folder `github_parts` opens, containing the `.partNNN` files
   (24 MB each), a `.sha256` check file and `Join_Parts.bat`.
3. On GitHub, open **Add file → Upload files** and drag in everything from `github_parts`. You can
   upload up to 100 files at a time.
4. To get the tool back, download all the parts plus the `.sha256` file and `Join_Parts.bat` into one
   folder. Double-click `Join_Parts.bat`. It rebuilds the zip and checks that it is identical to the
   original. Then unzip it and start the .exe.

## 8. Data folder

```
%USERPROFILE%\GST_Reconciliation\          (set GST_RECON_HOME to change)
  gst_recon.db                 clients, encrypted credentials, settings, audit log
  portal_config.json           your edited portal locators (created on first save)
  Logs\application.log        Logs\launcher.log (start-up messages of the window-less .exe)
  Clients\<Client>_<GSTIN>\FY_2025_26\
      Table_8A\  Purchase_Register\  Journal_Register\  Debit_Note_Register\  Credit_Note_Register\
      Extracted_Files\  Reconciliation_Reports\  Logs\
```

---

## 9. Project structure

```
app.py                      Streamlit UI (all pages)
launcher.py                 start-up entry point (used by the .exe; runs without a console window)
Stop_GSTR9_Tool.bat         stops the background tool (copied next to the .exe by build_exe.bat)
Split_For_GitHub.bat        splits the built .exe zip into 24 MB parts for the GitHub website (25 MB limit)
Join_Parts.bat              rebuilds and verifies the zip from those parts
gstrecon/
  classic.py                reconciliation engine – Python port of the browser tool's recon-engine.js
  xlio.py                   Excel/CSV reading identical to SheetJS (raw values, merged headings, real sheet size)
  dataset.py                sheet choice (B2B for the portal file), header row, mapping, validation
  recon.py                  runs the engine, RCM summary, report row layout
  manual.py                 manual links, unmatch / blocked pairs, confirm, reviews, audit trail, smart find
  report.py                 Excel workbook (same sheets as the browser tool)
  clients.py, vault.py, db.py, fernet_compat.py, paths.py, config.py, logging_setup.py
  portal/automation.py      GST Portal assistant (login, CAPTCHA prompt, Table 8A download)
  portal/portal_config.json editable portal steps
sample_data/                samples: Tally Purchase / Journal / Debit Note / Credit Note Registers, GSTR-8A (B2B + CDNR), client master
tests/                      pytest suite; tests/reference/ holds the original JavaScript engine for
                            differential testing
startup.bat / start.sh      run from source
build_exe.bat, gstr9_recon.spec, .github/workflows/  .exe packaging
```

## 10. Tests

```bash
python -m pytest -q
```

* **Differential tests**, which need Node.js and are skipped without it: the original JavaScript engine
  (`tests/reference/recon-engine.js` + SheetJS) and the Python engine are run on the sample files and
  on 40 randomly generated messy registers. These include invoice-format variants, FY suffixes, typos,
  mixed date styles, Dr/Cr amounts, duplicates, wrong GSTINs, RCM and total lines. Records, mappings,
  counts, totals and **every reconciliation line**, down to the explanation text, must be identical.
* The original tool's **99 planted cases** (`tests/reference/expected.json`) are checked against the
  Python engine.
* Import, manual work, report, vault, clients, ZIP safety, and the GST-portal assistant against a
  local mock portal. The real portal is never contacted.

## 11. Troubleshooting

* **"DLL load failed while importing _rust"** – fixed in v1.1 (python3.dll is bundled and a
  built-in encryption fallback exists). If you built an older version, rebuild with this one.
* **Do not run or build from a OneDrive folder.** Copy the folder to e.g. `C:\GSTR9Recon\`.
* Install the Microsoft Visual C++ Redistributable (x64) if a "DLL load failed" error mentions
  another module: https://aka.ms/vs/17/release/vc_redist.x64.exe
* Port 8501 busy: the app is probably already running – open http://localhost:8501.

## 12. Limitations to know

* The default portal locators are best-effort and must be verified against the live portal.
  Expect to adjust them occasionally; the manual fallback always works.
* Table 8A layouts differ across years. Check the auto-mapping on first use of a new format.
  Amendment sheets (B2BA/CDNRA) are not selected by default.
* "Potentially Matched" items are suggestions that need your judgement.
