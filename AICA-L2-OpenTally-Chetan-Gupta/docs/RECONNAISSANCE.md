# Reconnaissance — TallyPrime on this machine

All statements below were observed on 2026-12-05 in this session on this Windows host, or are
explicitly marked **[assumption]** / **[unverified]**. Nothing here is copied from Tally's source,
assets or documentation tables.

## 1. Target identity

| Item | Observed value | How observed |
|---|---|---|
| Product | TallyPrime, Series A 7.2.0, Build 29802 | `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*` → DisplayVersion |
| Publisher | Tally Solutions Pvt. Ltd. | same registry query |
| InstallDir | `C:\Program Files\TallyPrime` | registry InstallLocation |
| Installer supplied by user | `F:\Carrer\Projects\OpenTally\Target\setup.exe` (72,347,912 bytes) | `ls -la` |
| Install date | 2026-12-05 ~00:30 local | installation activity report + file mtimes |
| Signed by | Tally Solutions Pvt Ltd (Authenticode valid) | installation activity report |

## 2. Install footprint (`C:\Program Files\TallyPrime`)

| File | Size | Role (observed/inferred) |
|---|---|---|
| `tally.exe` | 18,485,952 | main desktop application |
| `tallygatewayserver.exe` | 4,259,008 | gateway/licence server process |
| `tallyscheduler.exe` | 5,595,328 | Windows service "Tally Scheduler 1.0" (Auto, LocalSystem, running) |
| `tallymigrationtool.exe` | 21,545,664 | migrates older Tally data |
| `Setup.exe` | 3,364,616 | repair/update helper |
| `tallyapp.dat` | 12,761,410 | application definition data |
| `tallyres.dat` | 55,588,864 | resource data (strings, UI resources) |
| `tallywin.dat` | 2,692,504 | Windows UI definition data |
| `capsules\tally.tip` | 62,565,014 | TDL/definition capsule |
| `capsules\tally.cif`, `tally.dif`, `updates.tuf` | small | capsule index/update metadata |
| `lang\0000arabic.dct` | — | only extra language dictionary present |
| `logs\tallyscheduler.log` | 8.5 KB, UTF-16LE | scheduler log, no company activity |

Directories: `appdata\` (notifications, scheduler), `config\scheduler`, `capsules`, `lang`, `logs`.

## 3. Configuration (verbatim values, `tally.ini`)

```
Tally Gateway Server=localhost:9999
User TDL=Yes
Default Companies=Yes
Data=C:\Users\Public\TallyPrime\data
ShowDashboardOnCompanyLoad=No
Client Server=None
ServerPort=9000
Enable ODBC Server=Yes
EnableOptimizedBatchProcessing=Yes
EnableOptimizedReportsLoading=Yes
EnableOptimizedCmpLoading=Yes
MigrationTallyPrimePort=9009
MigrationToolPort=9509
IncrementalBackupBufferLimit=1024
Config=C:\Program Files\TallyPrime
LangPath=C:\Program Files\TallyPrime\lang
Export Path=C:\Program Files\TallyPrime
Width=1920
Height=1080
ComfortView=Bright
ShowBtmToolbar=Yes
```

`tallygateway.ini`: `LicServerPort=9999`.

Consequences recorded for the spec:
- An **HTTP/XML integration surface is enabled by default** (`ServerPort=9000`, `Enable ODBC Server=Yes`).
- Company data is a **folder of files** at `Data=...`, not a DB server. The folder exists and is **empty**.
- Export defaults to the program directory (a real-world permission trap worth replicating deliberately, not by accident).
- Only `localhost:9999` is configured as gateway; no licence server is set.

## 4. Service, network and system changes caused by the install

From `Target\Instrallation Activity.md` (before/after snapshot report, 43 changes):

- Service **Tally Scheduler 1.0** added: Auto start, LocalSystem, `C:\Program Files\TallyPrime\tallyscheduler.exe`, running.
- Listener **TCP 10089 loopback only** by `tallyscheduler.exe`.
- Two **inbound firewall Allow rules** for `C:\program files\tallyprime\tally.exe`, Profile **Public**, any port.
- Autoruns entry for `tallyscheduler.exe` (verified signer).
- ODBC registration touched `C:\Windows\ODBC.INI` and `ODBCINST.INI`.
- No `Tally` ODBC driver is currently reported by `Get-OdbcDriver` **[observed: filter returned nothing]** — the INI edit is present but no driver row surfaced to this PowerShell query.

Security notes to carry forward (not fixed by us): Public-profile inbound allow rules for a business
application are broader than necessary; the ODBC INI was modified without a visible driver entry.

## 5. Current runtime state

| Probe | Result |
|---|---|
| `tasklist` | only `tallyscheduler.exe` (PID 16260) — **Tally itself is not running** |
| `netstat` for 9000/9999 | **no listener** |
| `C:\Users\Public\TallyPrime\data` | exists, **empty** |
| `%APPDATA%\TallyPrime` | does not exist |
| `C:\TallyPrime*`, `%USERPROFILE%\TallyPrime*` | none |
| Licence state | **unverified** — no company exists, no licence dialog observed |

## 6. What this means for reverse engineering

1. **There is no data to inspect yet.** Every behavioural claim about vouchers, reports, masters or
   validation must come from the running application, not from this install.
2. **The viable observation channel is the XML/ODBC surface on port 9000 plus the UI itself.** The
   `.900` company files are proprietary and are *not* a documented format; we will not parse them.
   Compatibility will be via Tally's public integration surface (XML envelopes over HTTP, ODBC) —
   that is also how third-party Tally integrations already work.
3. **UI parity needs the app on screen.** A native Windows window cannot be inspected by the browser
   preview tools used for web work. Either the user drives Tally and supplies screenshots, or the
   user authorises launching it and screen capture of that window.
4. **TDL (`capsules\tally.tip`, `User TDL=Yes`) is Tally's customisation language.** Reimplementing a
   TDL interpreter is out of scope for any first release **[assumption, to confirm]**; our customisation
   model would be documented and declarative instead.

## 7. Open questions (block spec work)

1. Which functional slice is release 1? (TallyPrime as a whole is a multi-year surface.)
2. Which stack? (Decision pending.)
3. Is live UI observation authorised, and by which route?
4. Which licence, and how do we handle the "Tally" trademark inside the name OpenTally?

These are asked as numbered options at the end of this session.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
