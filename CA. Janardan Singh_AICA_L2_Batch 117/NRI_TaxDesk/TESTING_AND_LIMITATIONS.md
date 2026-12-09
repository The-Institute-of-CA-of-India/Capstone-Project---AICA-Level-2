# Testing and Known Limitations

Version 1.4.0 (Tax Cases tab and sheet removed; regime, return dates and losses moved to Residency Facts). Tests executed on 8 December 2026, Windows 11, Python 3.12.10, PyQt6 6.12.1.

## 1. Automated tests

`python -m pytest`: **252 passed, 0 failed** (run again in a clean environment by
`build_windows.bat`).

| File | Covers |
|---|---|
| `test_database.py` | First run, CRUD, search, validation, duplicates, rollback, foreign keys, persistence, migration, the automatic client / financial-year link, audit, data location |
| `test_residency.py` | 182 / 60+365 / 120-day / 729-day boundaries, deemed residence, missing facts, old travel log conversion, override, scope of income |
| `test_tax.py` | Demonstration cases against hand-worked figures, slabs, rebate, surcharge and marginal relief, capital gains, set-off, heads of income, deductions, DTAA, foreign tax credit, interest, withholding, rule management |
| `test_import_export.py` | Demo Excel files import and reproduce expected results, bad files and rows, duplicates, PDF content and page numbers, Excel values and totals, formula-injection safety |
| `test_tabs_linked.py` | Menu structure, header case selector, DTAA by country of residence, links between tabs, checklist, report additions, sample-data coverage of every tab |
| `test_documents.py` | Every tab template in Excel, Word and PDF; hand-filled PDF form; plain Word / PDF tables; scanned and damaged files |
| `test_sample_data.py` | The files in `Sample_Data`, driven through the screens, give the figures in the guide |
| `test_backup.py` | Default and custom backup, restore, corrupt and incompatible files, failed replacement, demo database |
| `test_ui.py` | All 15 screens, every button, one-file upload and check, CRUD, unsaved-change prompt, exit prompt, restore, import preview, report export and print-to-PDF |

**How independent are the expected figures?** `tests/independent_expected.py` holds results
worked by hand, never imports the application, and each arithmetic step is repeated as an Excel
formula in the `Expected_Tax_Computations.xlsx` that the script writes. The same developer wrote both, so this checks the
code against the intended method, not the method against the law. **A tax professional should
review the workings.**

**How the interface was tested:** with Qt's offscreen platform and stubbed pop-up dialogs, plus
visual inspection of rendered screens and PDF pages. No person has operated the application with
mouse and keyboard yet.

## 2. Deployment tests

| Check | Result |
|---|---|
| Hidden end-to-end run of `python NRI_TaxDesk.py --self-test` | Passed |
| PyInstaller one-folder build and EXE self-test (file upload, demo load, every screen, PDF, Excel, print, backup, restore) | Passed |
| One-file EXE build and self-test (includes reading Excel, Word, fillable and table PDF) | Passed on 1.3.0 |
| Normal launch of script and EXE (LOCALAPPDATA redirected to a temporary folder): window process stays running and the database is created there | One-file EXE passed on 1.2.0; script not repeated since 1.0.0 |
| Inno Setup installer compile, install, upgrade, uninstall | **Not tested** - Inno Setup is not installed on the build PC |
| A clean PC without Python | **Not tested** |
| A physical printer; the Windows print and page-setup dialogs | **Not tested** (print output was verified to a PDF device) |

Creating a printer object on the build PC made its printer driver raise a handled Windows
exception (`0x80040155`) that appears in test logs. It did not stop execution.

## 3. Verification status of tax rules

| Status | Meaning |
|---|---|
| OFFICIAL | Read from an incometax.gov.in page during development |
| SECONDARY | From professional publications; not checked against official text |
| UNVERIFIED | Entered from the developer's knowledge; **verify before use** |
| USER_VERIFIED | Marked by you |

| Financial year | OFFICIAL | SECONDARY | UNVERIFIED |
|---|---|---|---|
| 2024-25 | 0 | 19 | 55 |
| 2025-26 | 39 | 13 | 15 |
| 2026-27 | 2 | 45 | 20 |

`incometaxindia.gov.in` and `indiabudget.gov.in` refused automated access, so the Acts, Finance
Acts, Rules and treaty texts themselves were **not** read.

Official sources used (for FY 2025-26 slabs, surcharge, rebate, cess, deduction limits,
residence tests, salary and house-property deductions, capital-gain rates and holding periods,
stamp-value tolerance, dividend rate and advance-tax threshold):

* https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1
* https://www.incometax.gov.in/iec/foportal/help/individual-business-profession
* https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/non%20resident%20-faq
* https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-0
* https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-2
* https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr-2/itr-2-faqs
* https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/tax-payments
* https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT__e-Filing_ITR%202_Validation%20Rules_AY%202026-27_V1.0.pdf

These are Department help pages and filing-utility validation rules, not the statute. OFFICIAL
means "stated on an official page", not "checked against the Act". `pib.gov.in` also refused
automated access.

**Still to verify for FY 2025-26:** advance-tax instalments; s.234A rate, s.234F fee and
rounding; Cost Inflation Index; 54/54F cap; 54EC 6-month window; family pension (new regime);
gift threshold; withholding rates on rent, NRO/NRE interest, professional fees and other
short-term gains; foreign-tax-credit certification threshold. Almost all of FY 2024-25 and
FY 2026-27 is also unverified or secondary. See `official_texts/WHAT_TO_DOWNLOAD.md`.

**All treaty entries are illustrative.** None was checked against a treaty or protocol.
Section numbers shown for the Income-tax Act, 2025 are partly from secondary mappings.

Some statutory conditions are written into the program rather than the rule table, for example
the 23-07-2024 and 01-04-2023 asset-classification dates, 31-01-2018 grandfathering, the
residency test structure, and the dividend expense cap. A change to the *structure* of the law
needs a code change.

## 4. Functional limitations

* Resident sale of land or building bought before 23-07-2024: the 20%-with-indexation cap is
  applied per asset. Where unused basic exemption or loss set-off also applies to that gain, the
  result is approximate - check it by hand. It is skipped, with a review point, when the Cost
  Inflation Index for the year is not configured (currently FY 2026-27).
* The fee for a revised return filed after 31-12-2026 (s.234-I) is not computed.
* Individuals only. No HUF, firm, company, trust or representative assessee.
* Not covered: return filing or ITR schedules; AMT; relief under s.89; clubbing; agricultural
  income aggregation; presumptive taxation; virtual digital assets; online gaming; ESOP
  deferral; unexplained income; exemptions other than 54, 54EC, 54F and 115F.
* Deductions under 80G (qualifying limit), 80E, 80DD, 80DDB, 80U and "Other" are limited only as
  shown on screen; check statutory ceilings.
* Depreciation is entered as one figure; there is no block-of-assets schedule.
* Current-year house-property and business losses are not set off against special-rate gains.
  Losses are not carried between years automatically; enter brought-forward amounts on the case.
* Capital gains: where one category has gains before and after a rate change in the same year,
  a gain-weighted rate is applied after set-off.
* Interest (234A/B/C) is a simplified computation; the filing date drives the months, and
  extended due dates must be entered.
* Treaty rates replace domestic tax only for interest, dividend and royalty/FTS. Tie-breaker,
  PE attribution, LOB and most-favoured-nation questions are for professional judgement.
* Foreign currency is converted by the user. Lower-deduction certificates are recorded, not
  applied for.
* Treaty articles supplied with the program and in the sample files are illustrative: article
  numbers are given only where known and are otherwise 'Verify in treaty'; no rate was checked
  against a treaty text. Qatar has no rates configured.
* The audit trail is still recorded in the database (for overrides and deletions) but there is no
  screen for it.
* Upload adds records; it does not update existing ones.
* Word and PDF are read only in the layouts listed in the manual. No text recognition for scans;
  Form 16, statements and other ordinary documents are not interpreted. Word and PDF files made
  outside the templates were tested only with simple tables - check every preview. Old .doc and
  .xls formats are not supported.
* Printed page breaks differ from the PDF (same data).
* Single user, one computer. No login and **no encryption** of database or backups.

## 5. Before relying on it for a client

1. Verify the rules listed under "Verify first" and mark them in **Tax Rules**.
2. Recompute two or three of your own completed cases and compare.
3. Clear every item on the **Review points** tab.
