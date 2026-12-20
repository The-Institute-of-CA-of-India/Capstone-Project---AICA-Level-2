# Installation, Build and Troubleshooting

## 1. Running from source (developers)
Requires Windows 10/11 64-bit and Python 3.12 or later. The project was developed and tested on Python 3.15.2.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install --upgrade pip
```

```powershell
pip install -r requirements.txt
```

Run the applications:

```powershell
python Payroll_Client.py
```

```powershell
python Payroll_CA.py
```

Run the tests:

```powershell
$env:QT_QPA_PLATFORM="offscreen"; python -m pytest tests -q -rs
```

If PowerShell refuses to run `Activate.ps1`, allow local scripts for your account only:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 2. Building the executables
```powershell
powershell -ExecutionPolicy Bypass -File build_scripts\build.ps1
```

The script:

1. runs the test suite and stops if any test fails;
2. builds `build_scripts\Payroll_Client.spec` and `build_scripts\Payroll_CA.spec` with PyInstaller (one-folder mode, no console window, own icons);
3. runs each packaged executable's headless self-test (`--selftest`). This runs the client → CA → client cycle on synthetic data in a temporary folder and opens every page of the GUI.

Output:

```
dist\Payroll_Client\Payroll_Client.exe   (+ _internal\ folder)
dist\Payroll_CA\Payroll_CA.exe           (+ _internal\ folder)
```

Each folder is about 360 MB, mostly Qt, NumPy, SciPy and scikit-learn. Distribute **the whole folder**, zipped. The `.exe` cannot run without `_internal\` beside it.

Spec notes:

- `build_scripts\payroll_common.spec.py` adds the tax configurations, database migrations and icons as data files, plus the scikit-learn submodules that PyInstaller cannot detect.
- It excludes unused heavy packages (pandas, matplotlib, tkinter, QtWebEngine, etc.).
- It bundles `python3t.dll` from `<python>\abi3t-compat` when present (see §6, problem 1).

## 3. Installing on a user PC
1. Unzip `Payroll_Client` (employer PC) or `Payroll_CA` (CA office PC) to a folder such as `C:\Program Files\PayrollConnect\` (needs admin rights) or `%USERPROFILE%\Apps\PayrollConnect\`.
2. Create desktop shortcuts:

```powershell
powershell -ExecutionPolicy Bypass -File build_scripts\create_shortcuts.ps1 -InstallDir "C:\Program Files\PayrollConnect"
```

   Alternatively, right-click the `.exe` › *Send to* › *Desktop (create shortcut)*.
3. Start the application and create the administrator account (see the user manuals).

**Where data is stored.** Data is kept outside the program folder, so the program can be replaced or upgraded without losing data:

| Item | Location |
|---|---|
| Database | `%LOCALAPPDATA%\PayrollConnect\client\payroll_client.db` (or `...\ca\payroll_ca.db`) |
| Exports, backups and logs (default folders) | `exports`, `backups` and `logs` under the same `%LOCALAPPDATA%\PayrollConnect\<app>` folder. Save dialogs let you choose any other location |
| Override for testing or demos | Environment variable `PAYROLLCONNECT_HOME` |

**Upgrading.** Take an encrypted backup, replace the program folder, then start the application. Database migrations run automatically.

**Uninstalling.** Delete the program folder and the shortcuts. The data in `%LOCALAPPDATA%\PayrollConnect` stays until you delete it yourself. Take a backup first.

## 4. Build verification (15 December 2026, this PC)
| Check | Result |
|---|---|
| PyInstaller 6.22.3 build of both specs | Completed. *First attempt:* both executables built, but at start-up they showed "DLL load failed while importing _rust" (see §6, problem 1). Fixed by bundling `python3t.dll` |
| Headless self-test of `Payroll_Client.exe` and `Payroll_CA.exe` (frozen) | All 7 steps passed in both executables: configurations, encrypted databases, client submit, CA verify/import/TDS (16 employees, 0 errors, Isolation Forest used), client import of approved payroll, xlsx/pdf reports, all GUI pages opened |
| Normal launch | Both executables open their "first-time setup" window |
| Clean rebuild with the fix in the spec, via `build.ps1` | Passed: 67 tests passed; both specs built; `python3t.dll` bundled; both frozen self-tests 7/7 with exit code 0. Each folder is about 363 MB |

Not verified: installation on a second PC without Python, Windows 10, and code signing. The executables are not signed, so Windows SmartScreen may warn on first launch.

## 5. Optional: code signing and installer
- Sign both `.exe` files with an organisation code-signing certificate (`signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256 <exe>`) to avoid SmartScreen warnings.
- An installer (e.g. Inno Setup) can wrap each folder. This is not part of Phase 1.

## 6. Troubleshooting
| # | Problem | Cause / fix |
|---|---|---|
| 1 | Packaged app shows "Unhandled exception … DLL load failed while importing _rust" | The `cryptography` wheel for Python 3.15 needs `python3t.dll`, which Python 3.15 keeps in `abi3t-compat`. Rebuild with the current `payroll_common.spec.py`, which bundles it. As a stop-gap, copy `<python>\abi3t-compat\python3t.dll` into `dist\<app>\_internal\` |
| 2 | Nothing happens when the `.exe` is double-clicked | Check Task Manager for a hidden instance. Run `<app>.exe --selftest "%TEMP%\st.json"` and read the JSON for the failing step |
| 3 | Windows protected your PC (SmartScreen) | The executables are unsigned. Choose *More info › Run anyway* only if the folder came from your own build. Otherwise sign them (§5) |
| 4 | Antivirus quarantines files in `_internal` | PyInstaller bootloaders are sometimes flagged. Add an exclusion for the program folder, or sign the build |
| 5 | Text shows as boxes in screenshots taken in offscreen mode | Set `QT_QPA_FONTDIR=C:\Windows\Fonts` |
| 6 | "database is locked" | Another instance is open on the same data folder. Close it |
| 7 | Forgotten admin password with no second admin | The encrypted PAN and bank fields cannot be recovered. Restore the last backup into a fresh installation and use the backup password |
| 8 | Excel `.xls` will not open in Excel ("file block settings") | An Excel Trust Center setting. Payroll Connect reads `.xls` itself (xlrd), so Excel is not needed for import |
| 9 | Build fails with "Hidden import … not found" warnings | These warnings are harmless when the self-test passes |
