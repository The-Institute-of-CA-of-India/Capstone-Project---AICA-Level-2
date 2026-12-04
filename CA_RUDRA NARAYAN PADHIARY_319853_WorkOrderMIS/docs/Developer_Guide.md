# Work Order / Service Order MIS Dashboard — Development & Testing Kit

This kit contains the complete source code of the MIS Dashboard together with tools to
run it on a Windows PC, test it, and package changes.

## Quick start (Windows)

1. Unzip the kit to a folder, for example `C:\WO_MIS_DevKit`.
2. Double-click **START_MIS.bat**.
3. Choose an option from the menu:

| Option | What it does |
|---|---|
| 1 | Starts a local web server and opens the app. Data is saved in this browser only. |
| 2 | Opens the app with **demo data** (fictitious work orders and four months of entries) for training and testing. It is stored separately from option 1 and can be reset at any time. |
| 3 | Opens the automated test suite: 60 checks of calculations, validations, roles, audit trail, reports and exports. A green panel means everything passed. |
| 4 | Full end-to-end test (needs Node.js): JavaScript syntax check, the 60-check suite, every main screen on desktop/tablet/phone sizes, and sample Excel/PDF/CSV files. Produces `tests\e2e-results\report.html` with screenshots. |
| 5 | Packages the app (without demo files) into `dist\WO_MIS_App_<date>.zip`. |
| 6 | Opens this guide. |
| 7 | Stops the local web server. |

Nothing needs installing for options 1–3 and 5–7: the launcher uses Python if it is
installed, otherwise a small built-in PowerShell web server (`tools\serve.ps1`).
Option 4 needs **Node.js LTS** (https://nodejs.org) and uses the Microsoft Edge or
Google Chrome already on the PC; the first run downloads one small package (`playwright-core`).

The local server listens on `http://localhost:8080`. If that port is busy, edit
`set "PORT=8080"` near the top of START_MIS.bat.

## Sign-in (User ID and password)

The app asks for a User ID and password. The first time it is opened, the owner creates the **Super Admin** ID. The Super Admin then creates a User ID and temporary password for each person in **Users & Settings → User IDs & passwords**; each person sets their own password at first sign-in.

- Option 1 (local development) starts with its own empty store, so it asks you to create a Super Admin there too — this is separate from the live app.
- Option 2 (demo) signs in automatically as User ID `demo`, password `Demo1234`.
- The test suite creates its own `superadmin` / `Test1234` in its in-memory database.

## Where the data lives

| Where you open the app | Storage |
|---|---|
| The published claude.ai link (live system) | Shared, hosted database — everyone sees the same data, with roles and audit trail. |
| Local development (option 1) or any other web server | This browser only (localStorage). Useful for development and trials, not for multi-user operation. |
| Demo (option 2) | A separate demo store in this browser. Reset with the button at the top. |
| Test suite (options 3 and 4) | An in-memory test database that disappears when the page closes. |

Real business data is never mixed with demo or test data.

## Folder structure

```
START_MIS.bat         launcher menu
README.md             this guide
app\
  index.html          the application page (same as the published version)
  demo.html           the app with demo data (development only, not deployed)
  app.css             styles: navy/white/grey theme, responsive layout, dark mode
  js\core.js          utilities, storage layer (hosted db / browser), calculation engine, permissions, audit trail
  js\charts.js        SVG charts (bar, stacked, horizontal, line, donut) with tooltips
  js\export.js        Excel (.xlsx), PDF and CSV writers — no external libraries
  js\reports.js       all report builders, alert engine, table rendering
  js\views.js         dashboard, alerts, work order master, monthly, registers, MIS, penalty, analytics, reports
  js\entry.js         daily entry form (production by shift, diesel with equipment status, employee-wise manpower with OT, notes)
  js\admin.js         audit trail, users and settings, backup/restore, help
  js\main.js          navigation, filters, routing, start-up
tests\
  test.html           automated test page (option 3)
  tests.js            the 60 test cases
  mock.js             in-memory test database and user used by the tests
  demo.js             demo data generator (option 2)
  e2e.js, package.json  end-to-end runner (option 4)
tools\
  serve.ps1           local web server (PowerShell)
```

## Database structure (summary)

| Collection | One record per | Contents |
|---|---|---|
| `wo/{id}` | work order | all master fields, assigned PMs/site users, penalty rule and approval |
| `sheet/{woId}_{YYYY-MM}` | work order × month | month target overrides, actual penalty, and every day's entry: production lines, diesel lines with equipment name/number/status, manpower, overtime, notes, custom fields |
| `config/settings` | — | company name, FY start, off days, custom fields, alert thresholds |
| `config/roles` | — | user id → role, active flag |
| `audit/{date}_{user}` | day × user | audit entries: time, user, action, record, field, previous and updated value |

All totals, percentages, balances, statuses and alerts are calculated from these records;
nothing derived is stored, so reports can never disagree with the entries.

## Making a change

1. Edit the files in `app\` with any text editor (VS Code recommended).
2. Run option 1 or 2 and refresh the browser (Ctrl+F5) to see the change.
3. Run option 3 (or 4) — all tests must pass.
4. If you changed a calculation, add a test case to `tests\tests.js` following the existing `test('name', () => { ... })` pattern.

Useful conventions:
- Every value shown on screen goes through `M.esc()` (prevents broken pages from odd characters in data).
- New report: add a builder to `js\reports.js` and an entry to `R.CATALOG`; it then appears on the Reports page and in the full workbook automatically.
- New screen: add `M.pages.<name> = { title, render(main) {} }` and a menu entry in `NAV` in `js\main.js`.
- Dates are handled as `YYYY-MM-DD` text and calculated in UTC to avoid time-zone shifts.

## Deploying changes

The live system is the published claude.ai app. To update it, run option 5 and give the
resulting ZIP (or the changed files) to Claude in a conversation, asking it to publish
them as a new version of the "Work Order MIS Dashboard" app. The data in the hosted
database is kept across versions.

The app also runs from any static web server (IIS, Apache, a shared folder served over
HTTP). In that case each browser keeps its own data, so use this only for single-user or
trial installations.

## Backup and recovery

In the live app: **Users & Settings → Download full backup (.json)**. Keep the file safe
(weekly is a good routine). **Restore from backup** writes the records back. A backup can
also be restored into the local development app (option 1) to investigate an issue on a
copy of real data without touching the live system.

## Troubleshooting

| Problem | Fix |
|---|---|
| Browser shows "This site can't be reached" | Wait a few seconds and refresh; or use option 7, then try again. |
| "The local server did not start on port 8080" | Another program uses the port. Change `PORT` in START_MIS.bat. |
| PowerShell window closes immediately | Your organisation may block PowerShell scripts. Install Python 3 (python.org, tick "Add to PATH") — the launcher then uses it instead. |
| Option 4: "npm install failed" | The PC needs internet access to npmjs.org once, or ask IT to allow it via the proxy. |
| Option 4: Edge/Chrome could not be started | Install or update Microsoft Edge. |
| Changes don't appear | Press Ctrl+F5 to reload without cache. |
