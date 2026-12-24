# Test results: version 0.3.4

Run on 23 December 2026 with Python 3.13 on Linux, using only the fictional files.

## Automated application checks: 86 passed, 0 failed

To repeat: `python -m pip install -r ../02_Code/requirements.txt -r requirements-test.txt`, then `python test_finsight.py`. n8n is simulated in this script.

```
PASS Fresh workspace starts empty; setup and login work
PASS Published master 01_Master.xlsx
PASS Published budget 02_Budget_2026.xlsx
PASS Published actual 03_Actuals_2026-11-30.xlsx
PASS Published actual 04_Actuals_2026-12-20.xlsx
PASS Published ar 05_Receivables_2026-12-20.xlsx
PASS Duplicate Delay automatically resolves to exactly one delay target
PASS Ignored duplicate source column warning shown
PASS Published ap 06_Payables_2026-12-20.xlsx
PASS Published inventory 07_Inventory_2026-12-20.xlsx
PASS Budget and actual financial controls reconcile
PASS Yearly/YTD columns; signed B−A; zero account suppressed
PASS Numeric header and cells right-aligned
PASS Excel totals and variance independently checked
PASS Numeric headers right-aligned in Excel
PASS Derived month available with prior month-end file
PASS Dashboard renders dashboard
PASS Dashboard renders ar
PASS Dashboard renders ap
PASS Dashboard renders inventory
PASS Dashboard renders working
PASS Dashboard renders admin
PASS Dashboard renders ai
PASS Dashboard renders preferences
PASS BU selection lists only mapped divisions
PASS Employee filter follows transaction division, not home master
PASS Back from note preserves filters
PASS Comment save preserves return link
PASS User date display default DMY
PASS Per-user date preference ISO
PASS Signed OWC control
PASS Formula without a calculated value is refused, not read as zero
PASS Wrong declared sheet size does not truncate data; control total mismatch blocks publishing
PASS Total column that disagrees with mapped divisions is refused
PASS Amount in an unmapped column is disclosed; a dash counts as nil
PASS Faulty demonstration file is refused
PASS Published master:customer cust.xlsx
PASS Partial master upload keeps columns it does not contain
PASS Indicators recognise main groups by name when codes differ
PASS Growth is N/A without prior-year data
PASS Published actual 08_Prior_Year_Actuals_2025-12-20.xlsx
PASS Sales growth 11.11% against the same date last year
PASS Percentages export to Excel as numbers
PASS Published actual probe.xlsx
PASS Derived month discloses a replaced prior month-end file
PASS LC highlight filter
PASS MDR highlight filter
PASS SE P&L report and export blocked
PASS Audit records the scope and AI permission granted
PASS Audit trail cannot be edited or deleted by the application
PASS Five failed sign-ins pause the username, even with the right password
PASS Other host names are refused
PASS No consent means no network call
PASS Mock n8n response displayed
PASS Cloud payload excludes master IDs and transaction records
PASS AI aggregates respect division filter
PASS SE AI evidence excludes P&L and inventory
PASS Questions naming a customer, code, document or e-mail are not sent
PASS Correct figures pass the figure check
PASS Invented figures are flagged to the reader
PASS Layout request is sent within the workflow's 800 character limit
PASS Brief popup shows sections, points and headline figures
PASS Claude's text cannot run as page code, and an unmatched figure is highlighted
PASS Evidence table is not displayed with a Claude answer
PASS Part-month actuals against a full-month budget are pointed out, month-end dates are not
PASS Mid-month date shows both variances: 32,130 full months and 21,102 by days
PASS Month-end date shows one variance only
PASS By-days estimate is not sent to Claude
PASS Brief exports to Excel with numeric figures and no second Claude call
PASS Exported brief marks the unmatched figure and holds no live formula
PASS Another user cannot export the brief
PASS Rule-based brief uses the same popup and export, labelled as not AI
PASS User sees the exact evidence before consenting
PASS Webhook on any other host rejected
PASS n8n Cloud address accepted only in its exact secure form
PASS User is told when figures pass through n8n Cloud
PASS Local n8n does not show the n8n Cloud notice
PASS Connection failures explain token, publishing and API key causes
PASS Webhook outage falls back to local rules
PASS Reset requires correct administrator password
PASS Production workspace refuses reset
PASS Periodic reset keeps master records and consumes the unlock file
PASS Backup restores into a new folder with the same profit and the original workbooks
PASS Full reset clears masters, facts and imported files
PASS Full reset leaves active admin, deactivates SE, disables cloud AI
PASS Audit trail survives a full reset
Completed 86 functional checks; n8n is simulated in this script.
```

## n8n workflow test

The workflow was imported, published and run in n8n 2.50.19. This test was made on version 0.3.0; the workflow file has not changed since. For the test only, the Claude address was pointed at a local simulator and test credentials were attached.

| Case | Expected | Result |
|---|---|---|
| Request without the webhook token | Refused | Passed: status 403 |
| Request with an unexpected field | Refused before Claude is called | Passed: status 500, no call made |
| Valid request sent from FinSight | Answer displayed, correct figure matched | Passed |
| Answer containing an invented amount | Amount flagged | Passed |
| Claude service error | Rule-based insights shown | Passed |
| Claude refusal | Rule-based insights shown | Passed |
| System prompt compared with 03_Prompts/Runtime_AI_Prompt.md | Identical | Passed |

## Live test with Claude

Made with version 0.3.1 on 23 December 2026 on the candidate's Windows computer, with n8n 2.50.19 on the same computer and a real Claude API key. Results were read from n8n's own run list.

| Case | Expected | Result |
|---|---|---|
| Request with a missing or wrong webhook token | Refused | Passed: status 403 |
| Briefs requested from FinSight | Claude answers through n8n | Passed: 5 of 5 runs succeeded; the latest took about 13 seconds |
| Runs not saved in n8n | No saved runs | **Failed**: all 5 runs were saved, with figures, answers and the webhook token |

The failure arose because the "do not save" settings in the workflow file were not applied on import. The setup guide now includes a manual step (step 4). A repeat check after that step has not been recorded.

Versions 0.3.2 to 0.3.4 added the popup, the Excel export and fixed instructions on layout and budget basis, and the by-days variance. These were tested in a browser with a simulated Claude answer, not yet with the real service.

The text displayed in FinSight for these runs, and its figure check, have not been recorded here.

## Libraries

The bundled libraries were confirmed to be complete for 64-bit Windows with Python 3.12, 3.13 and 3.14. The automatic installer was run on Linux. The candidate confirmed that `Start_FinSight_AI.bat` opens FinSight on Windows.

## Not tested

- A call through n8n Cloud.
- The 86 automated checks on Windows. They were run on Linux.
- Real company data or real ERP extracts.
