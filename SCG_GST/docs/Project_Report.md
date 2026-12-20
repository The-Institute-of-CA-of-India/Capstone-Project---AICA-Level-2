# GST SMART RECON
## Individual capstone project report
CA Suresh Chandra Gupta | ICAI AICA Level 2 | Batch 82 | 20 December 2026

## 1. Executive summary
GST SMART RECON is an offline Windows-oriented desktop reconciliation tool designed for the workflow of a chartered accountant. It compares invoice-level data from the purchase register (PR) with GSTR-2B, classifies matching and exception records, provides supplier-wise review and exports working papers. The objective is to reduce repetitive sorting and checking while preserving reviewer judgment. No reduction in actual processing time has been measured; the anticipated efficiency gain has not yet been quantified.

## 2. Problem statement and scope
Accounting exports and GST statements can use different invoice formatting, dates, amounts and labels. Manual Excel lookups may miss duplicates, notes, tax-head mismatches or timing differences. The proposed solution is a local, rule-based, repeatable comparison using prepared invoice-level Excel/CSV tables. It is not a GST portal connector, automated GSTR-3B filing system or statutory ITC eligibility engine. The financial-statement project is expressly outside scope.

## 3. Learning outcomes from AICA Level 2
Day 1 (AI assistants and prompting): define the problem and precise requirements, structure prompts and preserve client confidentiality.
Day 2 (GST workflows and advanced visualization): design exception classification, clear summary cards and a visual status dashboard.
Day 3 (Python essentials for CAs): apply Python desktop application development, validation, modular logic and Excel/PDF generation; Tkinter chosen instead of classroom PyQt5 to minimise dependencies.
Day 4 (full-stack applications): adapt the concept of separated presentation, business logic and output layers to local software, without deploying a web application.
Day 5 (automation and MCP): apply repeatable workflow design from import through review and export, without using n8n, MCP or any external service in the runtime.
Source: AICA L2 Batch 82 - Group Summary and Prompt Compendium.pdf, supplied by participant. Submission procedure follows the separately supplied How to upload your AICA Level 2 Capstone Project on GitHub.pdf.

## 4. System architecture and data flow
Input files -> sheet/header selection -> automatic/manual column mapping -> validation and preparation -> exact-key grouping -> duplicate isolation -> per-component/date comparison -> mutually unique approximate candidates -> exception classification -> review -> Excel/PDF export.
The three principal source modules are gst_smart_recon.py (Tkinter presentation), recon_engine.py (deterministic comparison and controls), and reports.py (openpyxl and ReportLab). Decimal values at two decimal places are used for comparisons; dates are interpreted in explicit formats. The application's data is held in memory and exported locally when requested. There are no network requests, AI APIs, credentials or telemetry.

## 5. Feature blueprint and implementation
1. Offline desktop Tkinter GUI with source loading and clear run status.
2. Purchase register import from XLSX/XLSM or CSV.
3. GSTR-2B invoice-table import with sheet and header-row selection.
4. Automatic column mapping with manual correction.
5. Structural GSTIN and checksum validation (not a live registration check).
6. Invoice number/date/type validation and missing/invalid monetary data flag.
7. Exact matching by GSTIN, document number and type.
8. Configurable amount tolerance per taxable and tax component, and date tolerance.
9. Approximate document number suggestions based on character similarity; unique mutual candidates only.
10. Taxable value, IGST, CGST, SGST and CESS difference computations.
11. PR-only exception classification.
12. 2B-only exception classification.
13. Duplicate and ambiguous key isolation, including invalid duplicates.
14. Credit/debit note classification and signed-value convention.
15. RCM classification flags and comparison of source indicators.
16. Original-document lookup for amendment review; no automatic netting/version-chain resolution.
17. Manual approve/reject suggested matches or mark other records reviewed, with notes.
18. Supplier-wise signed known tax totals and dedicated follow-up workbook sheet.
19. ITC review remarks, return-period differences, dashboard and result filtering/search.
20. Detailed Excel working paper and PDF summary/reference report, with provenance and review decisions.

## 6. Reconciliation method and controls
Valid records first enter exact-key groups. A duplicate group is quarantined. A unique pair is exact when dates and each amount agree, within tolerance when component and date differences do not exceed the configured limits, otherwise a mismatch. Only remaining valid records are evaluated for approximate suggestions: same GSTIN/type, date and amount tolerances, and invoice-number similarity threshold. A candidate must be unique in both directions. A suggested pair is pending until reviewed, and approval does not change source values or the original classification. All imported nonblank rows are represented once. Missing tax is not silently converted to zero; unmapped CESS is an explicit exception only where zero is known. Original-document reference search highlights potential amendment history but leaves treatment to the CA.
Known signed totals include all known cells, including exceptions and amendments, and exclude invalid numerical values. They are therefore not necessarily final reconciled or eligible ITC. The report displays invalid monetary row counts. The difference is PR minus 2B.

## 7. Sample and testing outcome
The fictional dataset contains 16 PR and 14 GSTR-2B rows producing 19 result records: exact 6, within tolerance 1, amount/date mismatch 3, suggested 1, PR only 1, 2B only 1, duplicate/ambiguous 3, invalid 1 and amendment review 2. PR known tax INR 2,784.00; 2B known tax INR 2,507.50; difference INR 276.50. One PR tax value is missing/invalid, so these are partial known totals, not an ITC claim. A sample suggestion is marked approved with a fictional review note. The 23 automated tests passed; Windows GUI/batch and live-scale validation remain pending. See the Testing Report for details.

## 8. Limitations and future enhancements
Prepared single invoice-table imports only; raw multi-section portal formats, JSON, Tally direct connection, multiple GSTIN recipient entities and line-item grouping are not automatic. Period labels do not restrict data; users must select correct source periods. No portal status, IMS eligibility, blocked-credit tests, receipt/payment verification or statutory time-limit computation. Amendment history is review-only, duplicate resolution is manual outside the engine, and rejected suggestions are not automatically re-paired; correct source and rerun. Reviews persist in exported files rather than a database; reruns clear session notes. Large datasets may need optimisation. Windows interaction, DPI and actual screenshots remain to be validated locally.

## 9. Professional responsibility and declaration
AI-assisted coding/documentation and automated tests were used in preparing this project; no AI is used by the application at runtime. The participant should verify, understand, customise where necessary and demonstrate the work, confirm course requirements and independently decide whether the ICAI submission declaration can truthfully be made. Use fictional data for public submission. No repository, pull request or form was published by the assistant.
