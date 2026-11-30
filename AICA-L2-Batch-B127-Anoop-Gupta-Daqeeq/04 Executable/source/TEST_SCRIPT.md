# Test script: Daqeeq (دقيق) v3.2

Set the **As-of date to 25-Nov-2026** on the Analyse tab so your numbers match. Test files are in `sample_data`, `sample_data\test_pack` and `sample_data\extra_test_files`.

## 0. Build

1. Extract the zip to a short local folder **outside OneDrive**, for example `C:\AICA` (long paths and OneDrive both break the build).
2. Double-click `Make Release Package.bat`. The window stays open and logs to `build_log.txt` (6 steps). It uses Python 3.13, 3.12 or 3.11 (it installs 3.13 with winget if only a newer Python is present) and builds in `C:\DaqeeqBuild`.
3. Result: `dist\Daqeeq.exe` and `Daqeeq-3_2_0.zip` (READ ME FIRST, Licence terms, User Manual .md and .pdf, Daqeeq.exe). The first build also creates the patch signing key in `%USERPROFILE%\.daqeeq-signing`.

On first start, v3 copies your v2 settings, owner list and run history from `Documents\Fawtara Readiness` to `Documents\Daqeeq`.

## A. First launch and layout

| # | Check | Expected |
|---|---|---|
| A1 | Start `Daqeeq.exe` | Window fits the screen; title "Daqeeq &#124; Fawtara Master Data Control"; Slate & Violet theme for a new user |
| A2 | Sidebar | Five headings: ANALYSE, CLEAN, VALIDATE, TRACK, SETUP; 14 tabs; "new" tag on Action Tracker, New Party Check, Go-live Checklist (first 5 launches) |
| A3 | Guided tour | 15 steps; the welcome step explains DAQEEQ; the last step offers "Choose my file" (no sample data) |
| A4 | Analyse drop zone | "Excel (.xlsx, .xls) or CSV from your SAP or any other ERP" |
| A5 | About | Name with Arabic, DAQEEQ table, "Independent tool, not affiliated with the Oman Tax Authority", no AICA line; error catalogue **closed** ("Error catalogue: 45 checks in 9 categories (Show)"). Open it, search "IBAN", close the app, reopen: closed again |
| A6 | Info buttons | Small (i) beside: Masked output; Set selected as survivor, Confirm merge, Not duplicates, Load balances; Approve all Auto, Approve selected, Export ERP update file, Export corrected master; the three VAT Check verdict buttons; Own entities on Cross-check. Hover shows the text; click keeps it open |

## B. Analyse

| # | File | Master type | Expected |
|---|---|---|---|
| B1 | `test_pack\01_quick_test_300_rows.xlsx` | Customer | Records 300, Findings 690, Fix before go-live 40, Dormant 174, 18 duplicate clusters with 44 codes |
| B2 | `test_pack\03_vendor_quick_test_200_rows.xlsx` | Vendor | Records 200, Findings 366 (76 in Supplier tax and payments, including VND-08/09) |
| B3 | `test_pack\04_own_entities.xlsx` | Own entity | Records 6, Findings 2 |
| B4 | `extra_test_files\Vendor_Master_Sample_500.xlsx` | Vendor | Records 500, Findings 905 = 613 planted + 290 dormant + 2 probable duplicates (not counted in the key). Compare with its ANSWER_KEY |
| B5 | `extra_test_files\Own_Entity_Master_Sample_12.xlsx` | Own entity | Records 12, Findings 10. Compare with its ANSWER_KEY |
| B6 | `customer_master_30k.csv` | Customer | Records 30,653, Findings 52,710, Fix before go-live 1,785, Dormant 17,698, 4,547 duplicate clusters, readiness 49.7%. The status line shows "Step x of 5" and a timer while it runs |
| B7 | `vendor_master_6k.csv` | Vendor | Records 6,216, Findings 9,451, Fix before go-live 325, 821 duplicate clusters, readiness 54.6% |
| B8 | Any `Daqeeq_...xlsx` or old `Fawtara_Readiness_...xlsx` report | | Refused (wrong-file guard) |

## C. Column mapping (new)

1. Open `test_pack\01_quick_test_300_rows.xlsx` in Excel, rename every header to Col 1, Col 2 ..., save as a new file.
2. Drop it on Analyse: the **Column mapping** screen opens, with sample values beside each field.
3. Match Legal name, VAT number, Party code and the rest; type a name such as "Test ERP" in "Save as"; click Use this mapping. Run: 300 records.
4. Drop the same renamed file again: no screen; the status line says "Using saved column mapping 'Test ERP'".
5. Settings > Saved column mappings lists it; Rename and Delete work. "Review column mapping" on Analyse reopens the screen at any time.

## D. Duplicates and balances (new)

1. After B1: 18 clusters (17 Exact, 1 Probable). The Entity column lists every entity that uses a code. Click **Load balances...** and choose a balances file (Excel or CSV with party code, entity and balance; SAP "1,250.000-" and "(90.000)" formats are read).
2. In each cluster the code with a balance becomes the survivor ("Has balance ..."). Where several codes hold balances, the most recently active one survives and the others are marked "Transfer balance before merge".
3. Export merge plan: new columns Balance, Balance to transfer, Survivor reason; Summary adds total balance in clusters, balance to transfer, and codes to block straight away (live formulas).
4. Names with notes now cluster: "Al Noor Steel (OLD)" and "AL NOOR STEEL - DO NOT USE" join "Al Noor Steel LLC"; "Closed Circuit Systems LLC" keeps its name.

## D2. Group-wide duplicates (new in 3.2)

Make a small file with these four rows (same VAT number OM1100012379 and CR 1234567 unless stated) and analyse it as Customer:

| Entity | Code | Legal name | Expected |
|---|---|---|---|
| E1 | C1 | Al Noor Steel LLC | |
| E2 | C1 | Al Noor Steel LLC | Same code in two entities: **not** a duplicate of row 1 |
| E3 | K77 | AL NOOR STEEL L.L.C. | Exact duplicate of C1 (same VAT, different spelling); its cluster shows C1 with entities "E1, E2" |
| E2 | C9 | Al Noor Steel LLC, VAT blank, CR 7654321 | Possible duplicate, check CR (type "Check CR", DUP-04) |

Settings > Main entity: type E3 and Save; re-run: when no code holds a balance and records are equally complete, K77 is the suggested survivor.

## E. Unexported work reminder (new)

1. Make two duplicate decisions or approve Auto fixes, then close the app: "You have ... not exported yet" with Export and close / Close without exporting / Cancel.
2. Same reminder when you start a new analysis.
3. After exporting, closing is silent.

## F. New Party Check (new)

1. Analyse B1 first (this saves the reference copy). New Party Check shows "Checking against: 01_quick_test_300_rows.xlsx, 300 records, saved ...".
2. Type the legal name of any record in B1 with " L.L.C. (OLD)" added, and its VAT number. Check party: **Stop: party already exists**, with the existing code listed as Strong.
3. Vendor mode (after analysing B2): enter a new name with the IBAN of an existing supplier: **Stop: IBAN belongs to another supplier** (payment-fraud red flag).
4. Save PDF evidence: one page with the result, issues, matches and approval lines; IBAN masked.
5. Settings > Clear New Party Check reference data removes the reference copies.

## G. Action Tracker and Go-live Checklist (new)

1. After B1: open items per owner team (dormant records are not tracked). Select rows, Set status, Reassign, Set due date. Export per team: one Excel file per owner with a formula Summary.
2. Analyse `test_pack\06_round2_BEFORE.xlsx`, then `07_round2_AFTER.xlsx`: items fixed in AFTER change to "Fixed (auto)".
3. Go-live Checklist: 14 default items. The "Customer master readiness" row turns Red/Amber/Green from the last analysis with an "(auto)" note. Set other statuses, Save, Export to Excel. The Dashboard's steering PDF shows the checklist line.

## H. Other tabs

| Tab | Test | Expected |
|---|---|---|
| Progress | Analyse 06_round2_BEFORE then 07_round2_AFTER | Before 1,062 findings, 74.0%; After 504, 85.6%; Resolved 598, New 40, Remaining 464. Trend labels: file name on line 1, date on line 2, never overlapping; hover a column for full details |
| E-invoice XML | Add folder `extra_test_files\XML_Test_Pack`, Validate | 6 Accepted, 10 Rejected; messages wrap in full; Location shows the short path, hover for the full XPath. Compare with its 00_Expected_Results |
| Cross-check | Files in `extra_test_files\CrossCheck_Test_Pack` | 13 matched pairs, 9 to review. Compare with its 00_Expected_Results |
| Cross-check | customer_master_30k + vendor_master_6k + own_entities | 365 pairs, 46 to review |
| Settings | "No intermediary bank needed for": type GB, Save, re-run B2 | UK suppliers no longer get VND-08 |
| Findings | Double-click an error code | About opens with that code highlighted in the catalogue |
| Progress (3.2) | Tick runs in the first column, Delete selected runs | Only the ticked runs leave the table and the trend; reports are untouched. "Show runs for" picks one file; a corrected master stays with its original. Clear all history empties it after a confirmation |
| VAT Check (3.2) | Narrow window or 125% scaling | Buttons read Look up, Capture, Translate, Next, Name matches, Name differs, Not found, all in full; each has an (i) with the full explanation; Ctrl+1/2/3 and Ctrl+N still work |

## I. Patches (new in 3.2)

1. Settings > Software updates shows "Daqeeq 3.2.0 (built-in, no patch installed)".
2. To make a test patch on the build PC: set `__version__` in `fawtara_readiness\__init__.py` to 3.2.1, double-click `Make Patch.bat`, type a one-line note. Result: `dist\Daqeeq-patch-3.2.1.dqp`.
3. Install patch... and pick the file: the note is shown; after restart Settings shows "Daqeeq 3.2.1 (patch installed on the built-in 3.2.0)" and About shows v3.2.1.
4. Open the .dqp with 7-Zip, change any file inside and save: Install patch... refuses it ("does not match its seal").
5. Remove patch, restart: back to 3.2.0.

Excel and PDF outputs keep the navy house style; every Excel file has live formulas, links and print set-up.
