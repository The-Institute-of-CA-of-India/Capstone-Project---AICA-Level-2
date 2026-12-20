# GST SMART RECON
**ICAI AICA Level 2 Individual Capstone | Batch 82**  
Participant: **CA Suresh Chandra Gupta** | Version 1.0 | 20 December 2026

## Problem and solution
Invoice-wise reconciliation between a purchase register and GSTR-2B is often repetitive and prone to matching errors, double counting and overlooked tax-head differences. GST SMART RECON is an offline Windows-oriented Python Tkinter desktop tool that classifies invoice-level records, preserves source references, provides a review workflow and produces Excel and PDF working papers. It is a reconciliation aid, not a return-filing or ITC entitlement engine.

## Course learning applied
- Day 1: structured prompting and defining a CA workflow, with confidentiality as a design constraint.
- Day 2: GST-related workflows and presenting data visually; a dashboard summarises exceptions.
- Day 3: Python programming, desktop GUI, Excel handling and report automation.
- Day 4: separating input, business logic, presentation and reporting (adapted to desktop; no web deployment).
- Day 5: repeatable workflow automation, without an external integration or MCP requirement at runtime.

AI-assisted development disclosure: ChatGPT was used to develop and test this code and prepare documentation. The application itself uses deterministic Python rules and has no AI model, API key, internet call, account, or cloud dependency at runtime. Participant should personally review, understand and demonstrate the code and comply with the course's originality and AI-assistance requirements before making any declaration.

## Quick start (Windows)
1. Extract the ZIP. Keep the folder structure. Install Python 3.12 with Tcl/Tk and pip if not already installed. Python 3.12 was used for automated tests.
2. Double-click `Install.bat`. It creates a virtual environment and installs the two pinned dependencies; first-time package installation usually requires internet. For an air-gapped setup obtain compatible wheels and dependencies on an approved machine and install using pip --no-index --find-links.
3. Double-click `Run_Application.bat`; choose **Load dummy sample**, then **Reconcile**.
4. Inspect Invoice results, Supplier summary and Dashboard. Filter Suggested match, select a record and click Review selected. Record a decision with a note.
5. Export Excel and PDF to a local folder. The sample reports already supplied demonstrate the outputs; they contain fabricated data only.
6. Run `Run_Tests.bat` for regression tests.

Alternative terminal commands:
```sh
python -m pip install -r requirements.txt
python gst_smart_recon.py
python -m unittest discover -s tests -v
```

## Supported input
One **invoice-level** data table per import (.xlsx, .xlsm or UTF-8 comma-separated CSV). Select sheet and header row. For multi-section GST portal workbooks, consolidate relevant invoice sections into one invoice-level table first; for Tally export a comparable voucher/invoice-level register. Use the sample data as a template. No direct JSON, XLS, IMS, portal login, Tally connector, live GSTIN verification or multi-file import. No aggregation of line items: consolidate deliberate splits first. Totals/subtotals should be removed. Put GSTIN and document number in text cells; leading zeros lost in a numeric Excel cell cannot be recovered. Use DD/MM/YYYY or ISO YYYY-MM-DD; Excel dates also work. Formula cells need cached values (or paste as values).

Required columns: GSTIN, Invoice No, Invoice Date, Taxable Value, IGST, CGST, SGST. Enter explicit zeros where a tax component does not apply. CESS is optional only when known to be zero; blank/invalid mapped amounts are flagged and excluded from known totals. Optional: Supplier, Document Type (Invoice/Credit Note/Debit Note/Amendment), RCM (Yes/No), Period, Original Invoice No, Original Invoice Date, ITC Remark. If type is unmapped it is assumed Invoice; unmapped RCM becomes Unknown. Credit-note amounts are converted to negative absolute values, debit notes stay signed as provided. Amendments and their original references are flagged for separate review, not netted automatically.

## Workflow and safeguards
- Import and map columns; labels can differ. Original file name, sheet and row are retained.
- Validate structural GSTIN checksum, invoice number and date, monetary values and type.
- Group by supplier GSTIN, case-normalised invoice number and document type. Exact keys are processed before suggestions. Duplicate/ambiguous groups never auto-pair. Compare dates plus each amount component independently; default tolerance INR 1 and 0 days.
- For remaining invoices, suggest only mutually unique approximate document-number matches within the same supplier/type and amount/date tolerances (default minimum character similarity 85%). No match is created across GSTINs.
- Classify exact, within tolerance, mismatch, suggested, PR only, 2B only, duplicate/ambiguous, invalid and amendment review. Status and review decision are separate. Rejecting/approving a suggestion does not rewrite source rows or totals.
- Review RCM, note type, return-period differences and source ITC remarks. ITC is never automatically declared eligible; tax sums are signed known component totals only.
- View KPI cards, status chart, invoice details, filters/search, supplier summary and review notes. Export a full Excel workbook (including category sheets, supplier follow-up, review decisions and chart) and PDF (summary, supplier and invoice details).
- No data is sent anywhere. Session data and decisions remain in memory until exported; rerunning or importing clears decisions. Keep exported working papers locally and secure the machine.

## Expected dummy demonstration
16 PR rows + 14 2B rows, represented by 19 result records exactly once per source row. Default settings: 6 exact, 1 within tolerance, 3 mismatch, 1 suggested, 1 PR only, 1 2B only, 3 duplicate/ambiguous, 1 invalid, 2 amendment review. Known signed tax: PR INR 2,784.00; 2B INR 2,507.50; difference INR 276.50. The PR includes one invalid tax cell; this is not a complete ITC claim or definitive liability. Sample export has one fictional suggested-match approval.

![Actual PDF report preview](sample_reports/Report_Preview.png)

## Tests and remaining validation
23 automated tests passed on Python 3.12 in Linux, using the sample files and temporary exports. The installed environment lacked a usable graphical display. Windows batch execution, GUI interactions/layout, actual screenshot capture, very large real files and portal-format variations are not yet verified. See the testing report. For genuine screenshots, use Windows Snipping Tool after running the dummy demonstration; save in `screenshots/`. The optional GUI smoke test (`python tests/gui_smoke.py`) can run the demo and check filtering on a graphical machine; optional Pillow supports screenshot capture. Do not represent the actual PDF preview as a GUI screenshot.

## Project contents
- `gst_smart_recon.py` desktop frontend; `recon_engine.py` reconciliation; `reports.py` report exports.
- `make_demo.py` synthetic dataset and sample report generator.
- `Install.bat`, `Run_Application.bat`, `Run_Tests.bat`, `requirements.txt`.
- `sample_data/`, `sample_reports/`, `docs/`, `tests/`, `screenshots/`.
- No client data, passwords, API keys, generated virtual environment, build/executable, or recorded video.

## Video and ICAI submission
Video link: **PENDING - participant to record and add an unlisted YouTube or anyone-with-link Drive URL.**  
Record the demo following the video script. Add genuine screenshots and the link before submitting. Follow the attached ICAI upload guide: fork the official [ICAI repository](https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2); upload the extracted **Suresh_Chandra_Gupta_GST_SMART_RECON** folder (not the ZIP) to your fork; commit; open a pull request from your fork to ICAI; copy the pull request URL; submit the [ICAI Google Form](https://forms.gle/cucnBGn34bVHFaxt9). The supplied guide specifies submission within 10 days of the batch's final day. Confirm deadline and eligibility with ICAI. Do not upload confidential data. Verify links in incognito mode, read and accept the declaration only if accurate and appropriate, and retain submission confirmation. Nothing has been published by the assistant.

## Limitations
This release supports prepared invoice-level tables, not arbitrary raw GST exports. Exact matching is not verification of eligibility, statutory time limits, receipt of supplies, payment, blocked credit, cancellation/registration status, IMS, amendments history or tax liability. Amendment reference lookup is informational and requires separate delta/history review. Credit note sign convention needs confirmation. Matching is one-to-one; duplicates and multi-line documents require human review. The app does not persist projects or automatically re-pair rejected suggestions. PDF is an overview with references/total tax; Excel is the detailed component-level audit trail. No external upload, automated supplier emails, executable, or Project 2 is included. Large input files can take time and import/render/export may temporarily block the UI.
