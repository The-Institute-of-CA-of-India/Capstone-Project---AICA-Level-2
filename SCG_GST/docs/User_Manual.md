# GST SMART RECON
## User manual | Windows desktop
Version 1.0 | CA Suresh Chandra Gupta | AICA Level 2 Batch 82

## 1. Install and run
Extract the package to a local folder. Install Python 3.12 (with pip and Tcl/Tk) if necessary. Double-click Install.bat to create the .venv environment and install dependencies. Installation can require internet; operation after installation is entirely offline. Double-click Run_Application.bat. If setup fails, use the error displayed in the command window. Do not upload the .venv folder to GitHub.

## 2. First demonstration
Click Load dummy sample, then Reconcile. Confirm 16 purchase-register rows, 14 GSTR-2B rows and 19 result records. Default per-component tolerance is INR 1, date tolerance is zero days, invoice similarity 85%. The KPI cards show the known tax sums, difference and match/exception record counts. The dashboard shows count by classification. Change tolerances and rerun if needed (existing review decisions are cleared after confirmation).

## 3. Prepare your own files
Export the purchase register from Tally/other accounting software and download GSTR-2B. Create separate invoice-level tables, excluding headings, subtotals and repeated item-level splits. Consolidate relevant portal sections, preserving note types, original invoice information, dates and signs. Do not combine different recipient GSTINs; confirm the period and entity before importing. Open the supplied dummy template to see the expected columns.
Mandatory fields: GSTIN, Invoice No, Invoice Date, Taxable Value, IGST, CGST, SGST. Optional: Supplier, Document Type, RCM, Period, Original Invoice No, Original Invoice Date, ITC Remark and CESS. Set unused mapped tax heads to 0. If CESS is not mapped, the application assumes zero, which is appropriate only when confirmed. A blank cell in a mapped tax field is an error. Dates: DD/MM/YYYY or YYYY-MM-DD or actual Excel date cells. Store invoice number as text to retain leading zeros. CSV must be UTF-8 comma-separated. XLS files must be converted to XLSX; formula cells need cached values or paste-as-values.

## 4. Import and map
Click Import Purchase Register and select the file. Choose the worksheet, enter its header row number and click Read headings if changed. Review the suggested mappings. Set the mandatory fields and optional ones where present; each source column can map to only one field. Click Import mapped rows. Repeat for GSTR-2B. Check displayed counts against your totals. If there are extra header/total rows, correct the input file and import again.

## 5. Configure and reconcile
Enter entity name and period label. These are report labels, not data filters. Enter non-negative amount tolerance per component and whole-day date tolerance. Enter document similarity as a percentage from 0 to 100. Click Reconcile. Inspect the control counts and invalid monetary rows. Known sums exclude invalid cells, so correct all errors before drawing a conclusion.

## 6. Interpret results
Exact match: same key/date and all five amounts agree.
Within tolerance: same key; each component and date difference is within the setting.
Amount / date mismatch: same key but one or more differences exceed the threshold.
Suggested match: mutually unique non-exact invoice-number candidate meeting other constraints; pending manual validation.
PR only / 2B only: no unique counterpart; check reporting timing, book entries, alternate documents or supplier follow-up.
Duplicate / ambiguous: repeated document key on either side; no automatic pairing. Inspect original records, correct or consolidate and reimport.
Invalid data: invoice/date/GSTIN/type/value validation failed; correct inputs.
Amendment review: original reference lookup where provided; verify amendment history and delta or replacement treatment separately.
All matches are review aids only. An exact match is not proof of entitlement. Review RCM, source ITC remarks, note types and period flags.

## 7. Review and report
Choose the status filter, decision filter or search by supplier/GSTIN/invoice. Double-click a row or use Review selected to see source file, sheet, row and component amounts. For a suggested match, choose Approved or Rejected after verification and enter a note. For other statuses, use Reviewed with a note. Decisions remain separate from original matching status and do not change the accounting totals. Rejecting a suggestion requires a corrected source or separate human reconciliation; the tool does not automatically search for a replacement.
Open Supplier summary to identify GSTIN-wise known tax values and exceptions. Open Dashboard to see counts. Export Excel for full source references, tax amounts and per-component PR minus 2B differences, exception sheets, supplier follow-up and review decisions. Export PDF for summary and invoice reference report. The reports represent all records, not only filtered rows. Use a local folder and secure your working papers. Save before closing; results and decisions are not saved as a reloadable project.

## 8. Troubleshooting
Setup fails: install Python with Tcl/Tk and pip; ensure package download access. Application does not start: use Run_Application.bat and read its error. Mapping fails: check duplicate headers, correct sheet/header and mandatory mappings. Invalid tax: enter explicit numeric values (including zero) and confirm sign convention. No match: verify GSTIN, date, invoice number, tolerance and type; do not simply widen tolerances without review. Excel/PDF export fails: close the destination file if it is open and choose a writable path. Large files: start with a smaller prepared extract; imports and output rendering may take time.
