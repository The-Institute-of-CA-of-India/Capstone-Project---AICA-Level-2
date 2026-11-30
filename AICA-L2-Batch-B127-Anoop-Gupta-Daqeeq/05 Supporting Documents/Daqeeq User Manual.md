# Daqeeq User Manual

**Daqeeq: Fawtara Master Data Control**, version 3.2.0

Independent tool, not affiliated with the Oman Tax Authority.

---

## 1. What Daqeeq does

Oman's e-invoicing programme (Fawtara) is mandatory from 1 April 2027 for taxpayers with annual supplies above OMR 5 million, and from 1 October 2027 for all other VAT-registered taxpayers (Tax Authority Decision 189/2026). Every e-invoice takes the buyer's and seller's VAT number, legal name, address, zone and identifiers from your master data. One bad master record fails every invoice that uses it.

Daqeeq reads your customer, supplier and own-company masters, checks every record against the official OTA PINT OM 1.0.1 rules, and turns the results into a ranked clean-up plan. It works in six steps:

| Step | What happens | Where in the app |
|---|---|---|
| Detect | Finds every error in the customer, supplier and own-entity masters | Analyse |
| Analyse | Groups findings by error type, severity and owner team | Dashboard, Findings |
| Qualify | Verifies VAT numbers on the OTA page and validates e-invoice XML | VAT Check, E-invoice XML |
| Eliminate | Merges duplicates, applies safe fixes and blocks dormant codes | Duplicates, Auto-Fix |
| Ensure | Stops new errors before a code is created | New Party Check |
| Quantify | Readiness score, progress trend and steering committee pack | Progress, Go-live Checklist |

Everything runs on your PC. Network access is blocked while an analysis runs.

## 2. Installation and first start

1. Copy `Daqeeq.exe` to a folder on your PC, for example `C:\Daqeeq`. Do not run it from inside the zip.
2. Double-click `Daqeeq.exe`. The first start takes 10 to 20 seconds while Windows unpacks it; later starts are faster.
3. If Windows SmartScreen shows "Windows protected your PC", click **More info**, then **Run anyway**. The file is not code-signed yet.
4. The window opens sized to your screen. A guided tour starts; click **Next** through it or **Skip**. Untick "Show this tour at startup" to stop it appearing.

Your PC needs Windows 10 or 11 (64-bit), 8 GB RAM (16 GB for masters above 50,000 records), and Excel or another spreadsheet program to open the reports. Nothing else needs installing.

Daqeeq keeps its settings and history in `Documents\Daqeeq`. If you used Fawtara Readiness v2, your settings, owner list and run history are copied across on the first start.

*Screenshot: Analyse*

## 3. The screen

The sidebar groups the tabs in the order of the work:

- **Analyse**: Analyse, Dashboard, Findings
- **Clean**: Duplicates, Auto-Fix, Action Tracker
- **Validate**: VAT Check, Cross-check, E-invoice XML, New Party Check
- **Track**: Progress, Go-live Checklist
- **Setup**: Settings, About

A small (i) next to a decision button explains what that button does to your data or your export. Hover to read it; click to keep it open.

## 4. Preparing your files

Daqeeq reads Excel (`.xlsx`, `.xls`) and CSV files exported from SAP or any other ERP or accounting system. The first sheet is read.

**Column names.** Common headers are recognised automatically, for example Customer Name, Name 1, Ledger Name, Display Name, VAT TIN, Tax Registration Number, KUNNR and LIFNR. If your file's headers are not recognised, the Column mapping screen opens (section 6).

**Fields that matter most for Fawtara:** legal name, VAT number, CR number or other identifier, party type, country, zone, city, address lines 1 to 3, post code and phone. Vendor files should also carry IBAN, bank country, reverse charge, WHT treatment, beneficiary bank SWIFT, intermediary bank and intermediary SWIFT.

**Typical exports:**

| System | Customer master | Supplier master |
|---|---|---|
| SAP | Transaction XD03 / BP list, or table KNA1 with KNB1 via SE16N; export to Excel | LFA1 with LFB1 and LFBK (bank) |
| Oracle / Dynamics | Customer list report with address and tax registration | Supplier list with bank accounts |
| Tally | Ledgers under Sundry Debtors, Display > List of Accounts, export to Excel | Ledgers under Sundry Creditors |
| Zoho Books | Contacts > Export > Customers (CSV) | Contacts > Export > Vendors |

Include an entity or company-code column when one file covers several companies. Include the last transaction date so dormant records can be found.

**Templates.** Three templates are available on request with the input layout, drop-down lists and a field guide: customer, vendor and own entity.

**Data protection.** Use a masked or test extract the first time you try Daqeeq outside the company network. Columns you do not need (credit limits, payment terms, notes) are dropped on load and never stored.

## 5. Analyse a master

1. Drop the file on the drop zone, or click **Browse for file...**.
2. Choose the master type:
    - **Customer**: buyer rules (VAT number or identifier, full address for tax invoices)
    - **Vendor**: supplier rules plus bank and tax checks
    - **Own entity**: your group companies as seller (seller VAT number, full address, telephone)
3. Set the **As-of date** (dormancy is measured from it) and the output folder.
4. Tick **Masked output (shareable)** if the report will leave the finance team.
5. Click **Run analysis**.

A 30,000-record master takes about 1 to 3 minutes on a typical laptop. While it runs, the status line shows the current step ("Step 3 of 5: Searching for duplicate customers and suppliers") and a timer. The result shows records analysed, findings, records to fix before go-live, dormant records, and records in duplicate clusters, with a findings-by-category table.

Daqeeq refuses its own reports, so a report cannot be re-analysed by mistake.

## 6. Column mapping

When your file's headers are not recognised, the Column mapping screen lists Daqeeq's fields on the left and a drop-down of your columns beside each one, with sample values so you can check the match.

1. Match at least two of Legal name, VAT number and Party code; match as many other fields as your file has. Fields marked * matter most for Fawtara.
2. Choose "(not in my file)" for fields you do not have.
3. Type a name in **Save as**, for example "SAP FBL5N export", and click **Use this mapping**.

Next time a file with the same headers is loaded, the saved mapping is applied automatically and the status line names it. **Review column mapping** on the Analyse tab reopens the screen. Saved mappings can be renamed or deleted in Settings.

## 7. Dashboard

*Screenshot: Dashboard*

- **Readiness score**: share of in-use records with no Critical or High finding. Dormant records and payment controls (VND-08, VND-09) are not counted.
- **Days to go-live, records to fix, effort, needed per week**: the workload to the go-live phase chosen in Settings.
- **Findings by category, readiness by entity, top error codes**: where to start.
- **Steering committee PDF (one page)**: readiness, KPIs, findings by category, top error types with the official rule, owner workload, trend, go-live checklist status and decisions requested. Counts only; safe to circulate.

## 8. Findings

*Screenshot: Findings*

Every finding with record, entity, party code, field, current value, error code, severity, error, official rule, how to fix, owner and action. Filter by category, severity, entity, owner or in-use status, or search. **Export filtered to Excel** writes a workbook with live formulas. Double-click an error code to open it in the error catalogue on the About tab.

**Severity.** Critical: the OTA will reject the invoice. High: likely rejection or tax risk. Medium: data quality issue. Low: housekeeping.

**Action.** Fix before go-live (in use and Critical/High), Fix in clean-up wave, Block (dormant): do not clean, Review.

## 9. Duplicates

*Screenshot: Duplicates*

Daqeeq treats the master as **one record per party for the whole group**:

- The same party code used by several entities is one record extended to each entity. It is **not** a duplicate; the Entity column lists every entity that uses the code (for example "OPCO-TRADING, OPCO-FOODS").
- Different codes with the same name, VAT number or CR number are the same party (**Exact**), whether they sit in one entity or in different entities, even when the name is spelled differently.
- Different codes with a similar name, the same phone or the same Arabic name are **Probable** duplicates.
- Different codes with the same name but different CR numbers are **Check CR**: possibly one party, possibly separate legal entities in the customer's group. Compare the CR certificates before merging. If the name already sits in an Exact cluster, the Check CR cluster shows the new code next to that cluster's survivor.

Names are compared ignoring case, dots, spacing, "LLC / L.L.C. / Co. / Company", "Al Noor / Alnoor", and notes such as "(OLD)" or "- DO NOT USE". Use the type filter (Exact, Probable, Check CR) to work through one kind at a time.

1. Select a cluster. The suggested survivor is marked.
2. Click another record and **Set selected as survivor** to change it.
3. **Confirm merge** (Ctrl+M) or **Not duplicates** (Ctrl+K).
4. **Export merge plan**: one row per record with decision, role (Survivor, Merge into, Keep separate), balance, balance to transfer and survivor reason; Summary with live formulas.

The suggested survivor follows this order: (1) the code with an open balance; (2) if several codes hold balances, the most recently active one; (3) otherwise the most complete record, then the most recent activity; (4) on a tie, the code used by your main entity (Settings). You can always choose another survivor.

**Load balances...** reads a trial balance or AR/AP ageing (party code, entity, balance). In each cluster the code holding a balance becomes the survivor; a code used by several entities adds up its balances. Other codes holding balances are marked "Transfer balance before merge". SAP formats such as `1,250.000-` and `(90.000)` are read.

Decisions are kept until you close the app or run a new analysis. If they have not been exported, Daqeeq reminds you first.

## 10. Auto-Fix

*Screenshot: Auto-Fix*

**Auto** proposals have one right answer: spacing, VAT number format, country codes, zone and identifier codes, IBAN spacing, phone and email format. **Review** proposals need a person: zone missing (set to MO), party type, Arabic name.

1. **Approve all Auto**, then approve Review items you agree with.
2. **Export ERP update file**: one row per party with only the approved new values, for your ERP team to upload. Daqeeq never writes to the ERP.
3. **Export corrected master**: your master with the fixes applied, analysed again so you can see findings fall.

## 11. Action Tracker

*Screenshot: Action Tracker*

Findings on in-use records become tasks for each owner team, with a due date by severity (Critical 14 days, High 30, Medium 60, Low 90). Dormant records are blocked, not tracked.

- Filter by master type, owner and status; search by code, entity or party code.
- Select rows to **Set status**, **Reassign** or **Set due date**.
- **Export per team**: one Excel file per owner with a formula summary.
- When the next analysis no longer finds an item, it changes to "Fixed (auto)". If a fixed finding comes back, the item reopens.

## 12. VAT Check

*Screenshot: VAT Check*

Load a list of VAT numbers or type one. The format check confirms OM followed by exactly 10 digits (IBR-003-OM). Then work through the list with the buttons under it; each has an (i) with the full explanation:

| Button | What it does |
|---|---|
| **Look up** | Opens the OTA's official VAT lookup page for the selected row with the number filled in. Type the CAPTCHA and press Search on the OTA page (Enter or double-click a row does the same) |
| **Capture** | Copies the registered name and effective date shown by the OTA into the row |
| **Translate** | Shows the Arabic name in English to help you compare; nothing in your master changes |
| **Next** | Moves to the next row (Ctrl+N) |
| **Name matches** | Registered and the name matches your master (Ctrl+1) |
| **Name differs** | Registered, but the OTA's legal name differs: update the ERP to the OTA name (Ctrl+2) |
| **Not found** | No registration for this number, or it is invalid: get the VAT certificate before invoicing (Ctrl+3) |

The Excel export keeps the full status wording ("Verified - name differs", "Not found / invalid"). Results save automatically.

## 13. Cross-check

*Screenshot: Cross-check*

Choose the customer master, the vendor master and, optionally, the own-entity master. Daqeeq matches on VAT number, then CR number, then legal name, and flags:

| Issue | Meaning |
|---|---|
| VATIN differs | Same party, different VAT numbers in the two masters |
| VATIN missing on one side | VAT number held in one master only |
| Name differs | Same VAT number or CR, different legal names |
| Intercompany code missing | Group company without an intercompany code on one side |
| Both customer and supplier | No conflict; confirm netting and self-billing |

## 14. E-invoice XML

*Screenshot: E-invoice XML*

Validates UBL invoices, credit notes, self-billing documents and Tax Data Documents with the OTA's official validation files, offline. Add files or a folder and click **Validate**. Each file is **Accepted**, **Accepted with warnings** or **Rejected**, with the rule ID, the full message and the location in the file (hover for the full path). Use it on ERP test invoices before user acceptance testing.

## 15. New Party Check

*Screenshot: New Party Check*

Check a new customer, supplier or own entity before it is created in the ERP.

1. Choose the party type and enter the details.
2. Click **Check party**. The same rules as a full analysis run on the single record, and Daqeeq searches the last analysed master of that type for the same VAT number, CR, phone, IBAN or a similar name. It also checks the other master (a new supplier that is already a customer).
3. Result: **Ready to create**, **Create after review**, **Fix before creating**, **Stop: party already exists**, or **Stop: IBAN belongs to another supplier** (payment-fraud red flag).
4. **Save PDF evidence** for the creation request, with approval lines.

The reference copy is saved automatically after each analysis: party code, entity, normalised name, VAT number, CR, phone and IBAN only, encrypted with your Windows login. The screen shows its age; after 30 days it asks you to re-run the Analyse tab. **Use another file...** checks against a different master. **Clear New Party Check reference data** in Settings deletes it.

## 16. Progress

*Screenshot: Progress*

Every analysis saves a snapshot of codes and counts. Choose a baseline and a run to compare: Resolved, New and Remaining findings, change by category, and readiness change. The trend chart shows the last 10 runs with the file name and date under each column; hover for full details. **Export comparison** writes the detail with live formulas.

Keeping the history clean:

- **Show runs for** lists every file analysed. Pick one to see only its runs in the table, the comparison and the trend. A corrected master exported from Auto-Fix stays with its original file. "All files" shows everything (useful when each month's export has a new file name).
- Tick runs in the first column and click **Delete selected runs** to remove them, for example test runs on sample data.
- **Clear all history** removes every run so the readiness trend starts fresh.

Deleting a run removes only its progress record. Your Excel reports and input files are not touched.

## 17. Go-live Checklist

*Screenshot: Go-live Checklist*

Fourteen standard Fawtara readiness items beyond master data (ERP mapping, numbering, transaction type codes, service provider, OTA connection, testing, self-billing agreements, training, sign-off), each with owner, status (Not started, Red, Amber, Green, Done), due date and note. The master data rows update from each analysis: Green at 85% readiness or above, Amber from 60%, Red below. Add items, Save, Export to Excel. The steering committee PDF shows the checklist status.

## 18. Settings

*Screenshot: Settings*

- **Analysis**: dormancy years (default 3), duplicate name sensitivity, main entity (the duplicate survivor tie-break), go-live phase, minutes per record, output folder.
- **Payments, New Party Check and column mappings**: countries that need no intermediary bank (as confirmed by Treasury), your name for New Party Check PDFs, clear reference data, saved column mappings.
- **Appearance and guided tour**: six themes (Slate & Violet default, Navy & Teal, Midnight, Royal Maroon & Gold, Emerald, Custom accent), tour at startup, take the tour now. Reports and PDFs keep the navy house style.
- **Software updates**: the installed version, and whether a patch is installed. **Install patch...** installs a Daqeeq patch file (.dqp) you received; **Remove patch** returns to the version built into the program. Both take effect at the next start (see section 19A).
- **Owners**: the owner-team list of values and which error codes each team owns.

## 19. About

*Screenshot: About*

Version, rule set, our approach, data protection controls, and the error catalogue (closed by default; open it to search all 45 checks by code, rule or keyword).

## 19A. Patches

From version 3.2, fixes and small improvements can arrive as a **patch file** (`Daqeeq-patch-3.2.1.dqp`, under 1 MB) instead of a new 290 MB program.

1. Save the .dqp file you received, for example in Downloads.
2. In **Settings > Software updates**, click **Install patch...** and choose the file. Daqeeq shows the patch version and its notes.
3. Close and reopen Daqeeq. Settings and About show the new version.

Daqeeq checks each patch's digital seal before installing it and again every time it starts. It refuses a patch made for a different version, a patch that was changed in any way, or one not made for your copy of Daqeeq. If a patch cannot start, Daqeeq opens the built-in version and tells you. **Remove patch** always returns to the built-in version.

A patch changes Daqeeq's own checks, screens and reports. A change to the underlying libraries still needs a new program file.

## 20. Error codes

| Category | Codes | Examples (official rule) |
|---|---|---|
| VAT identification | VAT-01 to VAT-06 | Missing VAT number (IBR-006-OM, IBR-016-OM), not OM + 10 digits (IBR-003-OM), dummy numbers, one VAT number on different names |
| Party name | NAM-01 to NAM-06 | Blank, placeholders, notes in the name, Arabic name missing |
| Address and zone | ADR-01 to ADR-08 | Address lines 1-3, city, post code (IBR-019-OM buyer, IBR-010-OM seller), zone not in CL-13-OM, free zone without SZLN (IBR-151-OM), country not ISO |
| Party classification | CLS-01 to CLS-03 | Party type missing, consumer with a VAT number, ministry not B2G |
| Registration and identifiers | REG-01 to REG-04 | No VAT number and no identifier (IBR-016-OM), identifier type not in CL-06-OM, CR missing or malformed |
| Contact details | CON-01 to CON-04 | Invalid email or phone, no contact, seller telephone missing (IBR-011-OM) |
| Duplicates | DUP-01 to DUP-04 | Exact (same name, VAT or CR on different codes) and probable duplicates anywhere in the group; same name with different CR numbers (check CR); conflicting VAT across entities |
| Record lifecycle | LIF-01, LIF-02 | Dormant but active, party code missing |
| Supplier tax and payments | VND-01 to VND-09 | Reverse charge, WHT, IBAN check digits, one IBAN on different suppliers, bank country, intermediary bank and SWIFT (VND-08, VND-09 are payment controls and do not affect readiness) |

## 21. Output files

All files go to the output folder (default `Documents\Daqeeq`). Names end `_CONFIDENTIAL` (internal) or `_MASKED` (shareable).

| File | Contents |
|---|---|
| `Daqeeq_<Type>_<file>_<time>.xlsx` | Summary (live formulas), one sheet per category, Record risk ranking, Duplicate clusters, Error catalogue, Field map (master field to PINT OM invoice field and rule), Column mapping |
| `Daqeeq_Merge_Plan_...xlsx` | Merge plan and summary |
| `Daqeeq_ERP_Update_...xlsx` | Approved new values per party |
| `Daqeeq_CrossCheck_...xlsx` | Matched pairs and summary |
| `Daqeeq_EInvoiceCheck_...xlsx` | Files, issues and summary |
| `Daqeeq_Steering_...pdf` | One-page steering committee summary |
| `Daqeeq_NewParty_Check_...pdf` | Master creation evidence |
| `Daqeeq_Actions_<type>_<time>\Actions_<team>.xlsx` | One action list per owner team |
| `Daqeeq_GoLive_Checklist_...xlsx` | Checklist and status summary |
| `audit_log.jsonl` | One line per run: time, file name and hash, counts; no record data |

Every Excel file has live formulas with links to the detail, A4 print set-up, fit to width, page numbers and the file path in the header.

## 22. Troubleshooting

| Problem | What to do |
|---|---|
| "This file cannot be analysed" | It is a Daqeeq report or its columns are not recognised. Use the original master export, or map the columns |
| Column mapping screen every time | Type a name in Save as so the mapping is remembered |
| Readiness shows 0% | The file has no in-use records for the As-of date, or the wrong master type was chosen |
| VAT Check page does not load | The OTA site needs internet access; the rest of the app works offline |
| New Party Check says no master analysed | Run that master type once on the Analyse tab, or use another file |
| Window too large or off-screen | Close and reopen; Daqeeq sizes the window to the screen it opens on |
| Text cut off | Check Windows display scaling; Daqeeq supports 100% to 150% |
| Analysis seems slow | A 30,000-record master takes 1 to 3 minutes on a typical laptop; the status line shows the step and a timer. The first start of the exe also takes longer while Windows unpacks and scans it |
| "The patch was not installed" | The file was changed, is for another version, or was not made for your copy. Ask for a new patch file |
| Old or test runs in Progress | Tick them and click Delete selected runs, or Clear all history |

## 23. Data protection

Daqeeq is built to support the controls of Oman's Personal Data Protection Law (Royal Decree 6/2022) and its Executive Regulations (Ministerial Decision 34/2024): local processing with network blocked during runs, data minimisation, masked and pseudonymised outputs, an encrypted minimal reference copy for New Party Check, a metadata-only audit log, and counts-only steering outputs. This is a design statement, not a certification or legal advice.
