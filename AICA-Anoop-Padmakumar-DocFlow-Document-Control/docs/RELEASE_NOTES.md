# DocFlow v1.0: release notes (30 Nov 2026)

First public version, submitted as the AICA Level 2 capstone.

## What is included
| Area | Content |
|---|---|
| Application | Streamlit screens: My work, Register document, Search, Status board, Ageing, Unpaid, History, Workflows, Audit trail |
| Workflow | Register, Stores (GRN scan), Document control verify, approval by amount, Accounts, Payment |
| Approval by amount | Up to 500 OMR no division approval; above 500 up to 1,000 Division coordinator; above 1,000 Division manager. Limits are configurable |
| Controls | GRN scan compulsory, invoice vs GRN amount check, maker and checker different people, return and reject routing, hash-chained audit log |
| Packaging | `DocFlow.exe` for Windows, `build_exe.bat` to rebuild it |
| Quality | 50 automated tests, all passing |
| Documentation | README, user manual, demo script, prompts used, test results, sample data |

## Download
`DocFlow.exe` (Windows 10 or 11, 64-bit). No Python or internet needed. Data is stored next to the exe in `DocFlow_Data`.

## Known limits
| Limit | Detail |
|---|---|
| Prototype | SQLite database, one computer, no e-mail sending |
| Unsigned exe | Windows SmartScreen shows a warning: More info, then Run anyway |
| Sample data | All users share one sample password; do not use real company data without a security review |
| Time zone | Times are shown in Oman time (Asia/Muscat); change `timezone` in `DocFlow_Data/settings.json` for another zone |
