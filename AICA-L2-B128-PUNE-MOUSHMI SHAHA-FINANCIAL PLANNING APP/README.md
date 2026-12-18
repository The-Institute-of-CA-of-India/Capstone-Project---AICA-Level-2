# Shaha & Associates Financial Consultants – Financial Planning App

A Windows desktop app for recording client details, risk profiling, goal-based planning,
investment calculators, product recommendations and printable / PDF client reports.

---

## 1. Running the app

**Normal use:** double-click **`dist\Shaha & Associates Financial Consultants.exe`**.
It is a single file – you can copy it to the Desktop, another folder or another computer.
Nothing needs to be installed.

On the first start the app creates its database folder and shows where it is.

**From the source code (for a programmer):**
```
venv\Scripts\python.exe main.py
```

## 2. Where your data is kept

Your data is **never** stored inside the .exe. By default it is in:

```
Documents\Shaha & Associates Financial Consultants\
    database\      clients.json, products.json, settings.json
    reports_pdf\   PDF reports (one sub-folder per client, plus "Calculators")
    backups\       automatic and manual backups (.zip)
    logo\          your uploaded logo
    error_log.txt  technical log of any problems
```

The full path is shown on the first start, in **Settings > Data & Backups**, in
**Settings > About**, and at the bottom of the main window.
The app remembers this location in `%APPDATA%\Shaha & Associates Financial Consultants\config.json`.

## 3. Changing the database location

**Settings > Data & Backups > Change Database Location…** and choose a folder, e.g. on the
D: drive or in a OneDrive / Google Drive folder.

* **Copy My Data** – copies everything to the new folder and uses it from now on. The old
  folder is left untouched as a safety copy (delete it yourself later if you wish).
* **Start Empty** – starts a fresh, empty database there.
* If you choose a folder that **already contains** a Shaha & Associates database (for example on a second
  computer), the app offers to switch to it.

If the database folder is missing at start-up (e.g. a pen drive not connected), the app
asks you to **Retry**, **Choose Folder** or **Use Default** – it never crashes.

## 4. Backing up and restoring

* A backup is made **automatically every time you close the app**; the last **10** are kept.
* **Settings > Data & Backups > Backup Now** makes one immediately.
* **Restore from Backup…** lets you pick a backup. Your current data is first backed up
  ("before-restore") so a restore can itself be undone.
* For extra safety, copy the `backups` folder (or the whole data folder) to a pen drive or
  cloud folder now and then.
* If a database file is ever damaged, the app tells you at start-up and offers to restore
  the latest backup.

## 5. Building the .exe yourself

1. Install **Python 3.11 or newer** from python.org (tick *"Add Python to PATH"*).
   Use the normal version, not the experimental *free-threaded* one (3.13t / 3.14t):
   PyQt6 cannot be installed on it. If both are installed, `build_exe.bat` picks the
   normal one automatically, and replaces a `venv` that was made with the wrong one.
2. Double-click **`build_exe.bat`**. It creates a private Python environment (`venv`),
   installs the libraries in `requirements.txt` and builds the program.
3. The result is **`dist\Shaha & Associates Financial Consultants.exe`** (about 70 MB).

**Technical self-check of a built .exe** (uses only the test folder you give, never your
real data; results go to `self_check_result.json` in that folder; run it twice to confirm
data survives a restart):
```
"dist\Shaha & Associates Financial Consultants.exe" --self-check C:\Temp\sa_check
```

## 6. Quick guide to the screens

| Screen | What it does |
|---|---|
| Dashboard | Client count, recent clients, quick search |
| Clients | Client profile tabs; search by name, mobile, PAN or ID; delete / restore; export to Excel / CSV |
| Risk Profile | 10-question questionnaire, score, category, advisor override with reason, history |
| Goals | Goals with inflation, SIP / lumpsum needed, surplus check; life & health cover needs |
| Calculators | Lumpsum, SIP, Step-up SIP, Goal SIP, SWP, STP, Inflation, CAGR, XIRR, EMI, Retirement – each can be printed / saved as PDF |
| Recommendations | Asset allocation by risk profile and goal period; eligible product categories; edit, then **Accept** |
| Reports | Full client report: Preview, Save PDF, Print (print and PDF are identical) |
| Settings | Business details, logo, disclaimer, assumptions, allocation rules, product master, password, data & backups |

**Toolbar:** New, Save (Ctrl+S), Search (Ctrl+F), Delete, Clear, Print (Ctrl+P),
Export PDF, Preview. On the client screens, Print / Export PDF / Preview produce the full
client report.

**Help > Run Calculation Tests** checks every calculator against known correct answers.

## 7. Important notes

* Rates of return, inflation, small-savings rates and tax notes in **Settings > Assumptions**
  and **Settings > Product Master** are starting values only – **verify and update them**.
* Projections are illustrative and not guaranteed.
* Amounts use Indian format (₹ 12,34,567). The extra "12.35 Lakh / 1.23 Crore" display can be
  switched on or off in **Settings > Assumptions**.

## 8. Optional login password

**Settings > Password** sets, changes or removes a start-up password. Only a scrambled
(hashed) form is stored. The password stops other people from opening the app; it does not
encrypt the data files, so also protect Windows itself with a password.

**Forgotten password:** close the app, open `database\settings.json` in Notepad, change the
line `"password_hash": "pbkdf2_sha256$…"` to `"password_hash": ""` (keep the quotes and the
comma), save, and start the app – it will open without a password. (Make a copy of the file
first, just in case.)

## 9. Project files (for a programmer)

```
main.py              start-up (data folder, error log, login, main window)
config.py            app name, colours, default settings, resource_path(), data-folder config
core/                calculations, goals, risk profile, recommendations, security, self-tests
data/                storage (atomic saves, backups), clients, product master
reports/             PDF report (ReportLab), charts (matplotlib), PDF preview / print rendering
ui/                  one file per screen, plus dialogs, widgets and theme
assets/              logo and icon bundled into the .exe
requirements.txt     libraries;  build_exe.bat  builds the .exe
```
