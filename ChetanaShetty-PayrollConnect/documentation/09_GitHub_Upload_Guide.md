# GitHub Upload Guide

## 1. What may and may not be uploaded
| Upload | Never upload |
|---|---|
| Source code (`core`, `database`, `services`, `import_export`, `reports`, `ui_common`, `client_app`, `ca_app`) | The client's and the CA's salary workbooks, or any real payroll sheet |
| `tax_configs/*.json` and `schema.json` | `*.db` databases (in `%LOCALAPPDATA%\PayrollConnect`) |
| `tests/` (the reconciliation test contains no data; it reads the workbooks from outside the repository) | `.payroll`, `.approvedpayroll`, `.pcbak` backups, `.pckey` key cards |
| `sample_data/` – `demo_data.py`, `make_sample_files.py` and the three `Business Solutions_*` sample files (all synthetic) | `build/`, `dist/`, `.venv/` |
| `documentation/`, `docs/screenshots/` (synthetic data only) | Exported reports (xlsx, pdf, csv) |
| `assets/`, `build_scripts/`, `requirements.txt`, `README.md`, `LICENSE`, `.gitignore` | Passwords, keys, tokens of any kind |

The `.gitignore` file blocks all the excluded types. Before every push, check what is staged (step 3).

## 2. First upload
If you received the project as `PayrollConnect_GitHub.zip`, extract it first. The extracted `PayrollConnect` folder is already clean: no databases, builds or real workbooks.

**Without Git (browser only):** create the repository, then *Add file › Upload files*. Drag the **contents** of the extracted `PayrollConnect` folder (not the folder itself) into the page and commit. GitHub's web upload accepts up to 100 files at a time, so upload the folders in two or three batches if needed.

**With Git:**
1. Create an empty **private** repository on GitHub (no README), e.g. `payroll-connect`.
2. In PowerShell, from the `PayrollConnect` folder:

```powershell
git init
```

```powershell
git add .
```

```powershell
git status
```

3. **Read the `git status` list.** It must contain no `.xlsx`, `.xls`, `.csv` (other than under `sample_data`), `.db`, `.payroll`, `.pcbak`, `.pckey` or `.pdf` files. If one appears, remove it from staging with `git rm --cached <file>` and add its pattern to `.gitignore`.
4. Search staged files for anything that looks like a PAN (the demo data uses an obviously synthetic pattern). Review any hit before committing:

```powershell
git grep -n -E "[A-Z]{5}[0-9]{4}[A-Z]" -- . ":!sample_data" ":!tests"
```

5. Commit and push:

```powershell
git commit -m "Payroll Connect v1.0.0 - capstone submission"
```

```powershell
git branch -M main
```

```powershell
git remote add origin https://github.com/<your-account>/payroll-connect.git
```

```powershell
git push -u origin main
```

## 3. Releases (executables)
Do not commit `dist/`. To share executables, zip `dist\Payroll_Client` and `dist\Payroll_CA` separately and attach them to a **GitHub Release** (Releases › Draft a new release › tag `v1.0.0`). The zips contain no data, because data is created on first run under `%LOCALAPPDATA%`.

## 4. If confidential data was pushed by mistake
1. Make the repository private immediately.
2. Remove the file and rewrite history, for example with `git filter-repo --path <file> --invert-paths`. Then force-push.
3. Treat the data as exposed. If key cards or backups were pushed, inform the client, generate new keys (reinstall), and change the backup password.
