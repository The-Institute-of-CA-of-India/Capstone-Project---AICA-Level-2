# Build 7 verification report

CA Unmesh Bhome | ICAI Membership No. 125660 | AICA Level II, Batch 127 | Muscat, Oman | Build #7 | 30 November 2026

## Scope and environment
Actual rerun from the packaged Build 7 source against a newly seeded, isolated temporary SQLite database. Existing user records were not used or changed. Python 3.13.5 on Linux. Source SHA-256: `3d6c4ac3d814e74955c935a72e71572a958e6edbf25ca87c84ccb1fca020ba38`. The suite is inherited from Build 5; only its expected version label was previously adjusted to Build 7. It does not comprehensively exercise new Build 7 UI controls.

## Regression execution
Command: `python -m unittest discover -s tests -v`

```text
test_01_seed (test_regression.Build5.test_01_seed) ... ok
test_02_accounts_roles (test_regression.Build5.test_02_accounts_roles) ... ok
test_03_all_dashboard_views (test_regression.Build5.test_03_all_dashboard_views) ... ok
test_04_manager_and_group_filters (test_regression.Build5.test_04_manager_and_group_filters) ... ok
test_05_master_and_kyc (test_regression.Build5.test_05_master_and_kyc) ... ok
test_06_lifecycle_and_back (test_regression.Build5.test_06_lifecycle_and_back) ... ok
test_07_inactivity_and_reminder (test_regression.Build5.test_07_inactivity_and_reminder) ... ok
test_08_scoped_exports (test_regression.Build5.test_08_scoped_exports) ... ok
test_09_locks_and_junior (test_regression.Build5.test_09_locks_and_junior) ... ok
test_10_ticker_and_assets (test_regression.Build5.test_10_ticker_and_assets) ... ok
test_11_economics (test_regression.Build5.test_11_economics) ... ok

----------------------------------------------------------------------
Ran 11 tests in 2.520s

OK
```

## Additional actual export verification
Generated CSV, XLSX and PDF from authenticated Build 7 endpoints with Audit service, net quoted fee minimum OMR 1,000 and eight selected columns. CSV contains 18 data rows; checked each service/fee against the requested filter and header count. Report HTML endpoint returned the filtered register. Outputs included in Sample_Reports. Export output visual review is separate from testing user interaction.

## Browser evidence and limitations
Attempted Chromium navigation to a newly launched local instance: blocked by administrator (net::ERR_BLOCKED_BY_ADMINISTRATOR). No live interactive Build 7 browser workflow was independently completed in this packaging environment. The Screenshots folder contains offline Chromium renders of actual HTTP responses with embedded app CSS/JS; these illustrate UI appearance only. Work mode reported separate live Chromium checks for Build 5, not Build 7. Windows manual UAT, document multi-upload, lease renewal, competitor form flow, saved-view and screenshot-email interactions remain to be confirmed. Do not present 11/11 as all features tested.

## Cross-check example
10,000 − 500 = 9,500 net fee; − 1,000 = 8,500 NFR; − 2,000 = 6,500 contribution; 8,500/2,000 = 425% recovery; 6,500/8,500 = 76.47% margin; reimbursement 950; VAT (9,500+950) ×5% = 522.500; total 10,972.500 OMR. Existing regression suite also asserts 9,000 NFR, 150% recovery and 33.33% margin for the separate baseline case of 10,000 fee, 1,000 payout and 6,000 cost.
