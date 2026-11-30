# Daqeeq (دقيق): Fawtara Master Data Control  v3.2

**AICA Level 2 Capstone Project.**

**Daqeeq** is Arabic for precise, accurate, meticulous. It also reads as the tool's workflow: **D**etect · **A**nalyse · **Q**ualify · **E**liminate · **E**nsure · **Q**uantify.

A desktop tool that finds the customer, vendor and own-entity master data errors that will make Oman Fawtara e-invoices fail validation, groups every anomaly by error type and owner team, and ranks the clean-up work. Everything runs offline on the user's PC.

Oman e-invoicing is mandatory from 1 April 2027 for taxpayers with annual supplies above OMR 5 million and from 1 October 2027 for all other VAT-registered taxpayers (Tax Authority Decision 189/2026). Each invoice takes the buyer's and seller's VATIN, legal name, address, zone and identifiers from the master. One bad master record fails every invoice that uses it.

**New in 3.2:** one record per party for the whole group: the same code in several entities is fine, while different codes with the same name, VAT number or CR number are duplicates within or across entities; same name with different CR numbers is flagged "possible duplicate, check CR" (DUP-04); duplicate survivor = the code with an open balance, then the most recently active, then the most complete, then your main entity. Sealed patch files (.dqp) so later fixes reach users without a new exe (Settings > Software updates). Progress tab: delete selected runs, clear history, show runs for one file. VAT Check buttons with short labels and fuller explanations. About 3.5x faster duplicate search on large masters, with step-by-step progress and a timer while it runs.

**New in 3.0:** renamed Daqeeq; New Party Check (validate a new customer or supplier against your last analysed master before it is created, including the IBAN fraud check); Action Tracker (findings as tasks per owner team, auto-closed on re-run); Go-live Checklist (feeds the steering PDF); balances file to pick the duplicate survivor; one party under 4-5 codes including names with notes such as "(OLD)"; column-mapping screen for any ERP export; foreign-supplier intermediary bank check (VND-08/09, payment control, not counted in readiness); grouped sidebar; info buttons on decision buttons; reminder before unexported decisions are lost; collapsible error catalogue; Slate & Violet default theme. Independent tool, not affiliated with the Oman Tax Authority.

**New in 2.0:** checks aligned to the official OTA **PINT OM 1.0.1** validation rules, vendor master module, own-entity (seller) checks, customer-vendor cross-check, offline e-invoice XML validator, one-page steering committee PDF, six colour themes, guided tour, and a window that fits any screen.

## Who it is for

| User | Typical master | How they use it |
| --- | --- | --- |
| Business group / conglomerate | 30,000+ customers and thousands of suppliers across several entities and ERPs, built over 20 years | One consolidated extract per master; results by entity; cross-entity conflicts; customer-vendor cross-check; intercompany codes |
| SME | Tally, Zoho Books or Excel, a few hundred to a few thousand parties | Export the ledger or contact list and run it as is. Column headers are mapped automatically |

## Quick start (source)

```bash
pip install -r requirements.txt
python -m fawtara_readiness sample_data/customer_master_30k.csv                       # customer, confidential report
python -m fawtara_readiness sample_data/vendor_master_6k.csv --type Vendor            # vendor master
python -m fawtara_readiness sample_data/own_entities.xlsx --type "Own entity"         # your group companies as seller
python -m fawtara_readiness sample_data/customer_master_30k.csv --mask               # shareable, pseudonymised
python -m pytest -q tests                                                             # 48 unit tests
python tools/gui_smoke_test.py                                                        # end-to-end app checks (headless)
```

Options: `--out` folder, `--as-of YYYY-MM-DD` (dormancy reference date), `--type Customer|Vendor|"Own entity"`, `--entity` (when the file has no entity column), `--mapping` (JSON column map).

## Desktop app (Windows)

| Tab | What it does |
| --- | --- |
| Analyse | Drop or browse a master file exported from SAP or any other ERP, choose the master type (Customer, Vendor, Own entity), run offline. Unrecognised column names open a mapping screen once; saved mappings apply automatically next time. The app refuses its own reports |
| Dashboard | Readiness score, days to go-live, records to fix, effort in person-days, records needed per week, findings by category, readiness by entity, top error codes. **Steering committee PDF**: one A4 page with counts only |
| Findings | Filter by category, severity, entity, owner or in-use status; search; export a filtered workbook |
| Duplicates | Review clusters across the whole group (Exact, Probable, Check CR), choose the surviving record, confirm or reject, load balances to pick the survivor, export a merge plan |
| Auto-Fix | Auto corrections (spacing, VATIN format, country, zone and identifier codes, IBAN format, phone, email) and Review items. Approve, export an ERP update file or a corrected master, re-analyse |
| VAT Check | Offline format check (OM + 10 digits, IBR-003-OM) and assisted verification on the OTA's official lookup page inside the app. Arabic-to-English name translation offline |
| Cross-check | Parties held in both the customer and vendor masters (VATIN, then CR, then name): conflicting VATINs or names, missing intercompany codes |
| E-invoice XML | Validates UBL invoices, credit notes, self-billing documents and Tax Data Documents with the **official OTA validation files** (Saxon-HE, offline). Verdict per file: Accepted, Accepted with warnings, Rejected, with rule ID and XPath |
| Action Tracker | Findings on in-use records become tasks per owner team with due dates and status; items close automatically when the next run no longer finds them; one Excel file per team |
| New Party Check | Check one new customer, supplier or own entity before ERP creation: same rules plus a duplicate search (VAT, CR, phone, IBAN, name variants) against an encrypted reference copy of the last analysed master; same IBAN on a different supplier is stopped as a fraud red flag; one-page PDF evidence |
| Go-live Checklist | Fawtara readiness items beyond master data with Red/Amber/Green status; master data rows update from each analysis |
| Progress | Every run saves a snapshot (codes only). Compare runs: resolved, new, remaining, change by category; full-width readiness trend with target line. Show runs for one file, delete selected runs or clear the history |
| Settings | Dormancy years, duplicate sensitivity, go-live phase, effort, output folder, owner list of values and code assignments, **theme** (Navy & Teal, Midnight, Royal Maroon & Gold, Emerald, Slate & Violet, Custom accent), guided tour on or off, main entity (duplicate survivor tie-break), **Software updates** (installed version, install or remove a patch) |
| About | Data protection (PDPL-Aligned), rule set version, error catalogue with the official rule behind each check |

- The window opens sized to the screen it starts on (any resolution and Windows scaling); every page scrolls; KPI tiles reflow. On Windows 11 the title bar takes the theme colour.
- A guided tour opens at every start. Untick "Show this tour at startup" to stop it; replay it from Settings.
- Every Excel file uses live formulas with links back to the detail and is print-ready (A4, fit to width, page numbers, folder and file name in the header). Excel and PDF outputs keep the navy house style whatever the screen theme.

## What it checks: 45 error codes in 9 categories

| Category | Codes | Examples (official rule) |
| --- | --- | --- |
| VAT identification | VAT-01 to VAT-06 | Missing VATIN (IBR-006-OM seller, IBR-016-OM buyer), not OM + 10 digits (IBR-003-OM), dummy numbers, one VATIN on different names |
| Party name | NAM-01 to NAM-06 | Blank, CASH/TEST placeholders, notes in the name, Arabic text in the English field |
| Address and zone | ADR-01 to ADR-08 | Address lines 1-3, city and post code missing (IBR-019-OM buyer, IBR-010-OM seller), zone not in CL-13-OM, free-zone party without SZLN (IBR-151/152-OM), invalid ISO country |
| Party classification | CLS-01 to CLS-03 | Missing B2B/B2G/B2C, consumer with a VATIN, ministry not B2G |
| Registration and identifiers | REG-01 to REG-04 | No VATIN and no identifier (IBR-016-OM), identifier type not in CL-06-OM, CR missing or malformed |
| Contact details | CON-01 to CON-04 | Invalid email or phone, no contact, seller telephone missing (IBR-011-OM) |
| Duplicates | DUP-01 to DUP-04 | Different codes for one party anywhere in the group (same name, VAT or CR number; similar name, phone or Arabic name); same name with different CR numbers (check CR); same party with conflicting VATIN across entities |
| Record lifecycle | LIF-01, LIF-02 | Dormant but active (3+ years), missing party code |
| Supplier tax and payments (vendor) | VND-01 to VND-09 | Reverse charge on an Omani supplier, foreign supplier without RCM or WHT treatment, IBAN fails ISO 13616 check, one IBAN on different suppliers, bank country differs from supplier country, no IBAN; foreign supplier without intermediary bank details or with a malformed SWIFT/BIC (payment controls, excluded from the readiness score) |

Rules run per master type: buyer rules for customers, seller rules for vendors and own entities. The **Field map** sheet of every report shows which master field feeds which PINT OM invoice field (IBT number) and the rules that check it.

## Results on the synthetic group masters (as of 25-Nov-2026)

| Measure | Customer master | Vendor master |
| --- | --- | --- |
| Records / entities | 30,653 / 6 | 6,216 / 6 |
| Findings | 52,710 | 9,451 |
| Dormant records to block instead of fix | 17,698 | 3,637 |
| In-use records to fix before go-live | 1,785 | 325 |
| Duplicate clusters (one party under several codes, group-wide) | 4,547 | 821 |
| Readiness (in-use records with no Critical or High finding) | 49.7% | 54.6% |
| Detection recall / precision vs ground truth | 97.4% / 98.0% | 100% / 99.9% |
| Run time on the build machine | about 25 s | about 6 s |

Cross-check (customer vs vendor): 365 matched pairs, 46 to review. E-invoice XML: all 61 official OTA example files accepted; the deliberately broken file rejected on IBR-003-OM and IBR-011-OM. See `docs/ACCURACY.md`.

**CFO logic built in:** a dormant record is cheaper to block than to fix, so it goes to "Block (dormant): do not clean" rather than into the clean-up queue.

## Data protection (PDPL-Aligned)

Offline processing with network access blocked during runs, data minimisation, keyed pseudonymisation, masking of VATIN, CR, Civil ID, passport and IBAN in shareable outputs, and a metadata-only audit log. Built to support the controls of Oman's Personal Data Protection Law (Royal Decree 6/2022) and its Executive Regulations (Ministerial Decision 34/2024). It is a design statement, not a certification. See `docs/DATA_PROTECTION.md`.

## Build the Windows exe

Double-click `Make Release Package.bat` (from a local folder, not OneDrive). It builds the single-file `Daqeeq.exe` and creates `Daqeeq-3_2_0.zip` with five files at the top level: READ ME FIRST.txt, Licence terms.txt, Daqeeq User Manual.md, Daqeeq User Manual.pdf and Daqeeq.exe. `build_exe.bat` alone builds a folder version (`dist\Daqeeq\Daqeeq.exe`). `run_app.bat` runs from source after one build.

## Patches (from 3.2)

Later changes can be shipped as a small sealed patch file instead of a new exe:

1. Make the code change, set `__version__` in `fawtara_readiness/__init__.py` to the next patch number (for example 3.2.1).
2. Double-click `Make Patch.bat`. It creates `dist\Daqeeq-patch-3.2.1.dqp`, sealed with the signing key that the first build created in `%USERPROFILE%\.daqeeq-signing` (back that file up; it never goes into the project, a zip or GitHub).
3. Users install it in **Settings > Software updates > Install patch...** and restart. **Remove patch** returns to the built-in version.

The exe checks every patch's seal before installing it and again at every start, refuses patches made for another version or changed in any way, and falls back to the built-in version if a patch cannot start. Patches carry Daqeeq's own code and rule files only; a new library or Python version needs a full rebuild.

## Project structure

```
fawtara_readiness/   engine: loader, checks, duplicates, scoring, report, field map, cross-check,
                     e-invoice validator, steering PDF, security, catalogue
  resources/pint_om/ official OTA PINT OM 1.0.1 code lists, validation XSLT and example invoices
app/                 desktop app (PySide6), themes, icon; daqeeq_main.py launcher and patching.py (sealed patches)
tools/               generators (customer, vendor), templates, test pack, Round 2 files, evaluation,
                     headless app test, screenshots, OTA resource import
tests/               unit tests
sample_data/         synthetic masters with ground truth, templates, test pack
docs/                data protection, accuracy, screenshots
reference/           the OTA resource packs as received
```

## Assumptions to confirm before go-live

- Rule files are the OTA 1.0.1 development packs dated 12-Aug-2026. Replace `reference/` and run `tools/import_pint_resources.py` when the OTA publishes the production release.
- CR length (6 to 8 digits), phone patterns, Oman post code (3 digits) and the 3-year dormancy rule are configurable in `config.py`.
- The tool checks format and consistency. It does not confirm registration with the OTA: use VAT Check for that.

All sample data is synthetic. Names, VATINs, IBANs and contacts are fictitious.
