# User manual and execution guide

CA Unmesh Bhome | ICAI Membership No. 125660 | AICA Level II, Batch 127 | Muscat, Oman | Build #7 | 30 November 2026

## 1. Installation and launch
On Windows 11 with Python 3.10+ installed, extract the complete project. Open CMD in the folder containing `run_app.py`. Run `python -m pip install -r requirements.txt` (first time), then `python run_app.py`. Open http://127.0.0.1:8767. Keep CMD open; Ctrl+C stops it. `INSTALL.bat` and `START.bat` provide the same operations. No cloud setup. The first launch seeds the fictional data in `data_5`; do not distribute a working database. To reset locally, stop the server and rename `data_5` to a unique backup name; restart. Never reset real data. Existing Build 5–7 local data is reused if placed in the same folder.

| Login | Role |
|---|---|
| admin | Administrator |
| partner, partner2 | Partners |
| manager, manager2 | Managers |
| user, user2 | Junior data-entry users |

All use the synthetic demonstration password `AicaDemo!2026`. Only use this for the demo.

## 2. Dashboard and navigation
Dashboard cards show active/all proposals, follow-ups, expiring bids, snoozed reminders, approvals, inactive/won/lost and manager workload. Click the relevant card and check the active heading. Apply available filters, search or select a manager/group. Use the bottom ticker speed slider or pause; click an alert to open its proposal. Go Back should restore the originating context; review any unsaved changes warning. Admin sees Administration; other roles should not.

## 3. Client and group master
Open Client master. Search before creating a fictional company; check duplicate warning and supply justification if appropriate. Choose existing group or independent, add contact details, and save KYC status. KYC completion requires a date. Admin can manage group assignment and active/inactive state. This is not a KYC verification or independence system.

## 4. Create and progress a proposal
1. Click New proposal. Choose a client, service (Advisory for a simple demo), and at least one responsible Partner/Manager. Enter receipt date, engagement details, optional deadline, expected decision date and notes. Enter service period from/to for Audit or Tax. Tender checklist/bid bond is conditional. No attachment or fee required. Click Create proposal & open Commercial Planning.
2. Confirm generated reference and Received status. Enter available quotation currency, exchange rate, fee, discount, internal cost, payout currency/rate, reimbursement and VAT %. Save commercial draft, skip or save & continue. A saved commercial draft may move Received to Drafting; merely opening a tab should not submit a quote.
3. In Submission, confirm saved fee and valid rates; enter actual date and notes, record original submission. Attach proposal files where appropriate. Submission opens Discussions & revisions.
4. Record communication mode, notes and next follow-up. Add amendments with audit history. Record a revised fee, discount, VAT and reason, then save the revision. Expand R0/R1 to review history. Add competitor intelligence with name, quote, currency/rate, date, source/reliability and notes. Multiple dated entries can be added separately; previous entries remain visible.
5. In Decision & closure choose Won/Lost/Withdrawn/On hold/other applicable status. Won requires final agreed fee; Lost requires reason. Use inactivity request and administrator approval for Inactive. Reactivation requires reason. Do not equate a won proposal with permission to commence work.

## 5. Documents and follow-ups
In an existing proposal expand Add documents, choose Email communication/RFP/Other/etc., enter description (required for Other), date received and one or more files. Click Attach selected documents. No file required just to create a proposal. Allowed attachment types include PDF, DOCX, XLSX, TXT, PNG, JPG/JPEG, CSV, EML; check limits in current interface (5 MB per file). Upload only fictional files. Original filename and upload metadata remain in the register. In follow-ups/expiring bids use snooze, dismiss or custom date/time where provided; use the snoozed register to review postponed alerts. Snoozing should not change the original business deadline.

## 6. Commercial demonstration inputs
| Input | OMR / rate |
|---|---:|
| Gross fee | 10,000 |
| Discount | 500 |
| Payout | 1,000 |
| Internal cost | 2,000 |
| Reimbursement | 10% |
| VAT | 5% |

Expected net fee 9,500; NFR 8,500; contribution 6,500; recovery 425%; margin 76.47%; reimbursement 950; VAT 522.500; quotation total 10,972.500. Use quotation and payout currencies OMR (rate 1). OMR equivalent internal calculations are not booked revenue. For foreign currency, enter OMR per unit (e.g. 0.3845 planning rate for USD); verify actual rate before use.

## 7. Reports and exports
Use **Reports** (the comprehensive proposal register, distinct from the dashboard). Select advanced filters: date basis/range, client(s), group(s), service(s), status, keyword, owner, fee ranges, competitor and other options. Use **Customise columns**, apply filters, click column headings to sort and save/load the browser-specific view. Export via far-right dropdown to CSV, Excel or PDF. Filtered output should match the requested scope and selected columns; choose a limited set of columns for PDF readability. The report includes generation date/time, actor and filters. Screenshot options capture visible screen or section, optionally mask financial fields; inspect for confidentiality before sharing. Email may require manual attachment where file sharing is unavailable. No automatic email sending.

## 8. Role and control walkthrough
Log in separately as partner and manager, inspect scoped manager workload and proposals. Manager may delegate permitted activities to junior; login as user to check restricted activity access. For concurrency use separate browser profiles and the same assigned proposal: one editor, the other read-only; Go Back releases editing access. Avoid stale browser tabs. If an editing conflict occurs, review the latest record and retry; do not ignore a genuine concurrent update.

## 9. Troubleshooting
- `python` not recognised: install Python and enable PATH, or use `py -3` for commands.
- Missing libraries: run the install command in the same Python environment.
- Port in use: stop previous Build 5–7 CMD session; reopen 127.0.0.1:8767.
- Invalid credentials: check spelling/case, use a fresh fictional folder if necessary without deleting existing data.
- Commercial save conflict: reopen the proposal, check other sessions; document recurring errors for UAT.
- If browser UI looks stale, Ctrl+F5. Do not overwrite assets independently of the application version.
- Application runs only on the host laptop in this build. Cloud Browser and other office computers cannot reach its localhost.

## 10. Validation and safe operation
Run `TEST.bat` or `python -m unittest discover -s tests -v`; tests use an isolated temporary database. Do not publish local runtime data or credentials other than the explicit demo accounts. Administrator backup is database-only; no verified full document restoration. Read known limitations before presenting the prototype.
