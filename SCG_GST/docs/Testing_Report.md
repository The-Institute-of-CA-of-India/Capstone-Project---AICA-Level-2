# GST SMART RECON
## Testing report | Release 1.0
CA Suresh Chandra Gupta | 20 December 2026

## Environment and method
Python 3.12.16 on Linux, openpyxl 3.1.5, ReportLab 4.4.10. Automated unit and integration tests were executed using Python unittest, with prepared synthetic input and temporary report exports. All tests use fabricated transactions, not real client data. The Windows desktop itself was not available; attempts to start a graphical display failed. GUI source compiled, but GUI launch and screenshots remain unverified.

## Automated results: 23 passed, 0 failed
Exact and tolerance cases: exact comparison, per-component tolerance, date tolerance, tax head mismatch (4).
Unmatched and duplicate cases: PR/2B-only totals, duplicate quarantine, invalid duplicate quarantine, exact-before-fuzzy, unique fuzzy and ambiguous fuzzy (6).
Document and flags: credit note sign, debit note type separation, amendment review, original reference lookup, RCM/ITC flags and period flag (6).
Input and validation: malformed GSTIN/invoice/date/amount, checksum, mapping, CSV + non-first header, blank mapped tax, invalid tolerance (6).
End-to-end: synthetic input XLSX, all nine statuses, 30 source rows accounted for exactly once, supplier control totals, workbook creation/reopen, Excel literal formula injection mitigation, review sheet and PDF output signature (1).
Raw test transcript: Automated_Test_Output.txt. Execute python -m unittest discover -s tests -v from the project directory or double-click Run_Tests.bat after installing.

## Demonstration control totals
PR rows: 16. 2B rows: 14. Result records: 19. Exact 6; within tolerance 1; amount/date mismatch 3; suggested 1; PR only 1; 2B only 1; duplicate/ambiguous 3; invalid 1; amendment review 2.
PR known taxable value 15,400.00; 2B 13,900.50; difference 1,499.50. PR known tax 2,784.00; 2B 2,507.50; difference 276.50. The PR has one invalid monetary row; the known sums are partial. No claim of ITC entitlement is made.
Sample export created with one fictional approval on the suggested match. XLSX re-opened with openpyxl. PDF generated and extracted with pdftotext; summary preview visually inspected. No actual Excel desktop rendering test.

## Pending local acceptance checklist
1. Run Install.bat on Windows with Python 3.12 and confirm dependencies.
2. Run Run_Application.bat; verify app launches and scales at your monitor resolution.
3. Load dummy sample. Check 19 records, all status counts and totals.
4. Test manual import of XLSX and CSV including mapping changes and wrong headings.
5. Review the suggested candidate, enter a note, approve; filter by decision.
6. Export to a writable local directory; open in Excel and PDF viewer. Compare totals and notes.
7. Test cancel dialogs, repeated imports, invalid tolerance and locked-file export.
8. Run optional tests/gui_smoke.py in a graphical environment; capture genuine screenshots of results, dashboard, review and supplier summary.
9. Test representative anonymised Tally/GSTR-2B layouts and realistic volumes; check time and memory. Do not upload those actual inputs.
Pending checks are not recorded as passes. There is no executable installer beyond the supplied batch launch/install scripts. The application is a capstone release, not production-certified accounting software.
