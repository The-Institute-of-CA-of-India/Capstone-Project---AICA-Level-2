# MigrateSure user guide

## Set up (once)
1. Unzip the folder to a simple path, for example C:\MigrateSure.
2. Double-click `1 install.bat` with internet on. Wait for it to finish.
3. Double-click `3 test.bat`. All tests should pass.

## Run
1. Double-click `2 run.bat`. The tool opens in your browser. No internet is needed.
2. Tab 1: select all files in `Sample data\A Clean set` in one go, or upload them one at a time. `Remove all files` clears them.
3. Tab 2: check column matching. Edit ledger accounts if needed. Save the mapping.
4. Tab 3: Run checks. Tab 4: see status and errors.
5. Tab 5: read the disclaimer and download the correction file.
6. Correct the source data, upload again, run again, then see Tab 6.
7. Tab 7: enter names and download the sign-off report. New ERP layout appears only when Ready.

To stop, close the black command window.

## Test with the sample sets (cut-over 30-09-2026)
| Set | Expected |
| --- | --- |
| A Clean set | Ready, no errors |
| B Planted errors | Not ready, 11 High and 4 Medium |
| C Extra checks | Not ready, 6 High (the unmapped Sales ledger raises two) |
| D Code mapping checks | Not ready, 5 High and 2 Medium. See `Answer key code mapping.xlsx` |
| E Edge cases that pass | Ready, no errors |
| F Limits that fail | Not ready, 2 High |
| G CSV with old headings | Ready, no errors |
| H Wrong files | Message: not in a required format |

Oracle `D Five segments` should be Ready. The full list of tests is in `Test checklist.xlsx`.

## Legacy account codes
The trial balance may have `account_code` and the mapping `legacy_account_code` and `account_type` (Asset, Liability, Equity, Income, Expense). The code is matched first and the name is the cross-check.
A matching code with a different name is Medium, or High when the account type also differs. Several codes may map to one new account. Without codes, ledgers are matched by name.
Keep codes as text in Excel so that leading zeros are not lost.

## Other downloads and screens
- Tab 3: download the list of all checks.
- Tab 4 and tab 8: suggested accounts for unmapped ledgers. Nothing is applied; update the mapping file yourself.
- Tab 6: shows the files used in the two runs compared.
- Tab 7 and tab 8: sign-off reports with a legacy code cross-reference.

## Build the .exe
1. Double-click `4 build exe.bat`. It takes several minutes.
2. The program is `dist\MigrateSure\MigrateSure.exe`. Share the whole `dist\MigrateSure` folder, not the .exe alone.
3. Test it on a laptop without Python.

## If something fails
Copy the full message from the command window into your AI assistant.
If `py` is not recognised, reinstall Python and tick "Add Python to PATH".

## Oracle segmented chart of accounts (tab 8)
A separate sample flow for Oracle Fusion and EBS. Nothing connects to Oracle.

1. Select all four files from `Sample data\Oracle segmented COA\A Clean set` together.
2. Click `Run Oracle checks`. Expect Ready.
3. Download the check report and the Fusion or EBS load file.
4. Repeat with `B Planted errors`. Expect Not ready, 8 High and 2 Medium. See `Answer key.xlsx`.
5. Repeat with `C Code mapping checks`. Expect Not ready, 4 High and 2 Medium. See `Answer key code mapping.xlsx`.

Segments, joined by "-": business unit, location, natural account, cost centre, product group,
intercompany, future 1, future 2. Business unit is the balancing segment.
Natural account series: 1 asset, 2 liability, 3 equity, 4 sales, 5 cost of goods sold,
6 other operating expense, 7 and 8 S&G. Cost centre for 5 to 8; product group for 4.
The load files are prototype layouts. Verify them against Oracle's official templates.
