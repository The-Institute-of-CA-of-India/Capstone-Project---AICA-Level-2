# NRI TaxDesk

Offline desktop application for Chartered Accountants and tax professionals to compute and
document Indian income-tax liability of NRI and returning-NRI **individuals**.

> **Professional working-paper tool. It does not file returns.** Every tax rule carries a
> verification status. Review `TESTING_AND_LIMITATIONS.md` before using any figure for a real
> client.

## 1. Run the program

Open `NRI_TaxDesk_v1.4.0.exe` (in the folder above this one). Nothing else needs installing.

To run from source instead (Python 3.10+):

```powershell
python -m pip install -r requirements.txt
```
```powershell
python NRI_TaxDesk.py
```

## 2. Test it

The `Sample_Data` folder (beside this one) holds fictional test files. Open
`Sample_Data\HOW_TO_TEST.docx`: it covers one-file upload with 11 checked client-years (every tab of
every case filled, treaty articles for seven countries), tab-by-tab upload in Excel, Word and
PDF, and error handling.

To recreate the folder:

```powershell
python tools\make_sample_data.py
```

Every data tab takes manual entry (**New / Save**) or **Upload Excel / Word / PDF**;
**Template...** gives a file in the right layout. **Select** and **Select All** tick rows for
**Delete** or **Export selected**.

## 3. Where your data is

| Mode | Data folder |
|---|---|
| Normal (script or EXE) | `%LOCALAPPDATA%\NRI_TaxDesk\` |
| Portable | `NRI_TaxDesk_Data\` beside the program: start with `--portable` or put an empty `portable.flag` file beside it |
| Explicit | `--data-dir PATH`, or the `NRI_TAXDESK_HOME` environment variable |

Inside it: `database\NRI_TaxDesk.db`, `backup\`, `reports\`, `logs\`.
The database and backups are **not encrypted**.

The `database/`, `backup/`, `reports/` and `logs/` folders in this project are placeholders;
live data is not written into the program folder.

## 4. Rebuild the Windows EXE

Single-file EXE (what is shipped):

```powershell
.\build_windows.bat onefile
```

The script creates its own build environment, runs the tests, builds `dist\NRI_TaxDesk.exe`
and self-tests it. Without `onefile` it builds the one-folder version that the installer
packages. Only `PyQt6.QtPrintSupport` is a hidden import; the data files of `docx` and
`pdfminer` are collected explicitly. The program needs no external files at run time. Replace
`assets\NRI_TaxDesk.ico` to change the icon.

## 5. Installer

1. Install [Inno Setup 6](https://jrsoftware.org/isinfo.php).
2. Run `.\build_windows.bat` (or compile `NRI_TaxDesk_Setup.iss` after building).
3. The installer appears in `installer_output\`.

It creates Start Menu and (optional) desktop shortcuts and offers to launch the application.

**Upgrade:** run the newer installer over the old one; data is outside the program folder and
is untouched. Take a backup first anyway.

**Uninstall:** Windows Settings > Apps > NRI TaxDesk. You are asked whether to delete data;
the default is **No**. If you installed for all users with an administrator account, other
users' data folders are never touched.

## 6. Tests

```powershell
python -m pip install -r requirements-dev.txt
```
```powershell
python -m pytest
```

## 7. Folder layout

| Path | Content |
|---|---|
| `..\NRI_TaxDesk_v1.4.0.exe` | The program |
| `..\Sample_Data\` | Test files and how-to-test guide |
| `NRI_TaxDesk.py` | Source code |
| `tests\`, `tools\` | Automated tests; sample-data generator |
| `assets\` | Icon |
| `official_texts\` | Checklist of documents still needed to verify tax rules |
| `USER_MANUAL.md`, `TESTING_AND_LIMITATIONS.md` | Manual; test results and limitations |

Command-line extras: `--generate-demo FOLDER` rewrites the demo upload file;
`--self-test FILE --data-dir DIR` verifies a build without opening a window.
