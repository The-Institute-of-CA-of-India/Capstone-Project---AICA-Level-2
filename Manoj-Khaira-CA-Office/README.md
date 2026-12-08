# CA Office

Office management software for a chartered accountancy practice: client register,
compliance work and due dates, month planner, staff workload, GST invoices and payments.

This is the Python version of `ca-office.html`. The screens are the same; data now
lives in a database on a server and users sign in.

## Install and run

Requires Python 3.11 or newer (developed and tested on 3.15).

```powershell
python -m pip install -r requirements.txt
```

```powershell
python -m caoffice serve --open
```

Or double-click `start.bat`. The app opens at <http://127.0.0.1:8000/>. On first run
you are asked to create the first account (only possible on the server computer).

## Move your data from the HTML tool

1. Open the old `ca-office.html` in the **same browser you used before**.
2. Team & firm → **Download full backup**.
3. In the new app: Team & firm → **Restore from backup**.

Records that fail validation are skipped and counted in the confirmation message.

## Users and backups

```powershell
python -m caoffice create-user <username>
```

```powershell
python -m caoffice reset-password <username>
```

```powershell
python -m caoffice delete-user <username>
```

```powershell
python -m caoffice list-users
```

```powershell
python -m caoffice backup D:\backups\caoffice-copy.db
```

Every signed-in user can see and change everything. Changes are recorded in the
`audit` table (who, what, when).

Data is stored in `%LOCALAPPDATA%\CAOffice\` (database `caoffice.db`, log
`caoffice.log`). Keep the live database out of OneDrive or other synced folders;
copy *backups* there instead. To restore a database backup, stop the app, replace
`caoffice.db` with the copy, and delete any `caoffice.db-wal` / `caoffice.db-shm`.

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `CAOFFICE_DATA_DIR` | `%LOCALAPPDATA%\CAOffice` | database and log folder |
| `CAOFFICE_HOST` | `127.0.0.1` | address to listen on |
| `CAOFFICE_PORT` | `8000` | port |
| `CAOFFICE_ALLOWED_HOSTS` | `127.0.0.1,localhost` | names users type to reach the app |
| `CAOFFICE_SSL_CERT`, `CAOFFICE_SSL_KEY` | none | enable HTTPS |
| `CAOFFICE_COOKIE_SECURE` | on if a certificate is set | set `1` behind an HTTPS proxy |
| `CAOFFICE_SESSION_HOURS` | `12` | how long a sign-in lasts |
| `CAOFFICE_TZ` | `Asia/Kolkata` | time zone for "today" on the server |

### Sharing with other computers in the office

By default only this computer can connect. To share, set `CAOFFICE_HOST=0.0.0.0`,
`CAOFFICE_ALLOWED_HOSTS` to the server's name or IP address, and **configure HTTPS**.
Without HTTPS, passwords and client data cross the network unencrypted. Also allow the
port in Windows Firewall. Do not expose the app directly to the internet.

Run one server process only (the sign-in rate limit is kept in memory). The app does
not install itself as a Windows service; use Task Scheduler to start it at logon.

## Tests

```powershell
python run_tests.py
```

* `tests/unit` – rules, validation, passwords, settings, and a comparison of the Python
  calculations against the original HTML script (needs Node.js and `ca-office.html`).
* `tests/integration` – API, database, security checks, backup and restore.
* `tests/smoke` – starts the real server and walks the main path over HTTP.

The screens themselves have no automated browser tests.

## Layout

```
caoffice/
  app.py       routes and security
  auth.py      users, sessions
  domain.py    due dates, planner, invoices, CSV
  models.py    validation
  store.py     reading and writing records
  db.py        SQLite schema
  static/      front end (from the original HTML)
```

## Behaviour to know about

* Statutory due dates are the defaults carried over from the HTML tool; they were not
  re-checked against current law. Check for amendments and extensions.
* If two people edit the same record, the last save wins.
* CSV text starting with `= + - @` is prefixed with `'` so spreadsheets do not run it.
* The Manrope font loads from Google Fonts; offline, a system font is used.
