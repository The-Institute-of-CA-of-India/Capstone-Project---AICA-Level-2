# TRACES Certificate Downloader — Form 130 / 131 / 133 (and Form 16 / 16A / 27D up to 2025-26)

> **AICA Level 2 – Capstone Project.** This repository copy contains **demo data only**.
> No real client names, TANs, TRACES User IDs or passwords are included. `Demo_Client_Credentials.xlsx`
> holds three fictitious clients (TANs starting `DEM…`, passwords `Demo@Pass…`) to show the Excel format.
> Downloaded certificates, the client database and the third-party TRACES PDF Generation Utility (`tools\`)
> are deliberately excluded. Use `python run_all_checks.py` to run the app against its built-in
> imitation of TRACES (simulation mode) – no real portal login is needed for a demo.


A Windows application for a CA office. It reads client logins from Excel and signs in to each client's
TRACES account in turn, with Chrome working in the background. It initiates the certificate requests you
select and downloads them in the same login. It converts the ZIPs to PDFs with the official TRACES PDF
Generation Utility and files them in client-wise folders. A full history and Excel reports are kept.
The app opens in your web browser at **http://localhost:8501**.

---

## 1. Start / stop

| | |
|---|---|
| First installation | `setup_windows.bat` (once), then `update_to_streamlit.bat` (once) |
| Start | double-click **`run.bat`**: the app opens in your browser. A minimised window "TRACES Downloader" is the app itself |
| Stop | **⏻ Exit application** (left panel), or close the minimised window |
| Already running? | Running `run.bat` again just opens the page again |
| Check everything | `python run_all_checks.py` (runs all automatic checks against a built-in imitation of TRACES) |

## 2. What happens in one run

```
START ─► clients strictly one by one:
   login (Chrome in background; you type the CAPTCHA in the app page) ─►
   initiate a request for every selected form / year / quarter (always a fresh one) ─►
   Refresh until 'Ready for Download' (up to 3 min) ─► download ZIP ─► PDF via TRACES utility
   (password = TAN in capitals) ─► file into the client folder, replacing older files ─► logout ─► next
```

* **No data / return not filed** for a quarter → status *No data*, the quarter is skipped, the run continues.
* **Old requests** ("Downloaded on <date more than 7 days ago>", or link expired) are never used; a new
  request is initiated automatically, also by REFRESH.
* Files TRACES needs longer than 3 minutes for stay *Requested*: use **REFRESH** later (one login per client).
* **"You've initiated login in another tab"** → *Continue* is clicked automatically.

## 3. Chrome in the background

Chrome runs headless, so nothing opens on screen. The CAPTCHA picture is shown in the app page with
**Login**, **🔄 New picture** and **Cancel**. If the TRACES page does not load headless, the app switches by
itself to a Chrome window placed off-screen. A step that would need you inside TRACES does not stop the run:
that quarter is marked *Needs attention*, with a screenshot. To watch the browser, turn on
*Settings → Show TRACES browser window*.

## 4. PDF certificates

* **Bulk (several clients):** always **without DSC**, fully automatic.
* **Single client:** you can choose **With DSC** (Download Selection). The utility then asks you to pick the
  DSC, and you type the token PIN yourself.
* The TRACES PDF Generation Utility is kept in `tools\pdf_utility` (auto-unpacked from `tools\TRACESPDFUtility*.zip`).
  Its window appears briefly while it converts. *Settings → Test PDF utility* saves its screen labels for support.

## 5. Screens

Dashboard · Clients · Download Selection · Download History · Pending Downloads · Failed & Attention ·
Reports · Folders · Settings · Activity Logs. The buttons along the top are START, PAUSE, RESUME, STOP,
RETRY, MISSING ONLY, REFRESH and Folder.

* **Clients:** import the Excel (paste its full path or upload it), add / edit / activate / deactivate / delete,
  Validate logins, and **Download all forms** (all enabled forms of the ticked clients, one login each).
* **Download Selection:** tick the clients, the year × quarter grid and the forms. *Client-specific override*
  gives one client its own grid. *All forms · 1 login* is for a single client. *All enabled forms per client*
  is a switch. The DSC choice is here too.
* **History / Pending:** Clear History and Clear Pending (files in your folders are never deleted).

## 6. Client master Excel (`Client_Credentials.xlsx` – see `Demo_Client_Credentials.xlsx` for the format)

| Column | Notes |
|---|---|
| Client ID | unique and permanent (links history) |
| Client Name, TAN, User ID, Password | required; a blank Password keeps the stored one |
| Active | YES / NO |
| Download Form 130 / 131 / 133 | YES / NO |
| Default Financial Year, Form 131 Statement Types, Notes | optional |

## 7. Security

* Passwords are Fernet-encrypted. The key is kept in Windows Credential Manager. Passwords never appear
  in logs, reports or exports.
* **The CAPTCHA is always typed by you.** The DSC token PIN is always typed by you in the utility.
* Data folder: `%LOCALAPPDATA%\TRACESDownloader` (database, logs, settings, screenshots, `selectors.json`).

## 8. Statuses

`Queued → Requested → Ready → Downloaded (ZIP) → Completed (PDF)`, plus *No data*, *Needs attention*
and *Failed*.

## 9. Folder layout

`<Download root>\<Client>_<TAN>\<TY 2026-27>\<Q1>\<Form 131>\` (editable on the Folders page).
A new download of the same period replaces the old ZIP and PDFs.

## 10. When TRACES changes its pages

Labels are in `selectors.json` (Settings → Edit portal selectors). Page maps and screenshots of any step
that was not recognised are in the Screenshots folder.

## 11. Project structure

```
main.py                   entry point (starts the browser interface)
app/web/streamlit_app.py  browser interface (all screens)      app/web/runtime.py  engine <-> page bridge
app/engine.py             one-by-one runs: login, request, wait, download, convert, retry
app/portal/traces.py      Chrome driver for the new (Flutter) and old TRACES sites
app/portal/base.py        status reading (incl. expired links)  app/portal/selectors.py  editable labels
app/pdf_utility.py        TRACES PDF Generation Utility automation   app/converter.py
app/database.py · app/excel_master.py · app/selection.py · app/years.py · app/reports.py · app/organizer.py
tests/                    unit tests, TRACES imitation and end-to-end checks (run_all_checks.py)
```
