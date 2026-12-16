# EnergyWatch — Windows setup, sample test and GitHub submission

Participant: CA. CHHITIZ JAISWAL  
Membership number: 304409  
Batch: AICA - L2B114 - COE KOLKATA

## 1. Extract the package

1. Copy/download the updated EnergyWatch_Capstone.zip onto your Windows PC.
2. Right-click the ZIP → Extract All → choose a simple location such as `C:\EnergyWatch`.
3. Open the extracted project folder containing `app.py`, `requirements.txt`, `run_windows.bat`, `data` and `docs`.
4. Keep the folder structure intact. Do not run the launcher inside the ZIP.

## 2. Install Python if needed

1. Open Command Prompt (Start → type `cmd` → Enter).
2. Run `py -3 --version`. Python 3.11 or 3.12 is recommended for this project.
3. If Python is unavailable, obtain the Windows installer from https://www.python.org/downloads/windows/ and install Python 3.12. Select the Python launcher and Add python.exe to PATH options where offered.
4. Close and reopen Command Prompt; repeat the version check.

If several versions are installed, use `py -3.12` in the manual setup below to select Python 3.12 explicitly.

## 3. Run EnergyWatch

### Easy route

Double-click `run_windows.bat` inside the extracted folder. It creates a `.venv` folder, installs dependencies and starts the app. Initial setup needs internet and can take a few minutes. Leave the command window open. Open http://localhost:8501 in Chrome or Edge if the browser does not open automatically.

### Manual route

1. Open the project folder in File Explorer.
2. Click its address bar, type `cmd`, then press Enter. Command Prompt opens in that folder.
3. Run these commands one at a time:

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

If you installed only Python 3.11, use `py -3.11` in the first command. No activation or PowerShell policy change is needed. To stop the app, press Ctrl+C in its command window. Close the browser only after saving downloads.

## 4. Test the built-in sample

1. Select **90-day sample**.
2. Set tariff **8**, currency **INR**, statistical tolerance **3**, minimum excess **15%**.
3. Keep the full display period: **2026-09-01 to 2026-11-29**.
4. Check these rounded dashboard values:

| Metric | Expected |
|---|---:|
| Consumption | 113,275 kWh |
| Energy cost | INR 906,197 |
| Total production | 40,468 |
| Period kWh/unit | 2.799 |
| Anomaly days | 5 |
| Idle review days | 13 |
| Flagged excess cost estimate | INR 22,941 |

5. In Consumption & production, inspect red anomaly markers and the production/intensity charts.
6. Open Investigation register. Inspect actual, expected, threshold, excess and reason columns (scroll horizontally if needed). Idle review days are not all anomalies.
7. Change tariff to 10. The five flags stay the same; flagged excess cost becomes approximately INR 28,676. Restore 8.
8. Change minimum excess to 100%. Fewer days should be flagged. Restore 15%.
9. Open Data quality: 90 valid rows and zero missing calendar dates.
10. Open Method & exports; download the workbook, report and CSV. Open the workbook and check its five worksheets.

## 5. Test the upload feature

1. Choose Upload your data.
2. Click Upload/Browse files (label may vary with Streamlit version).
3. Select `data\sample_90_days.csv` from the extracted project.
4. Keep each column mapped to its matching field. The totals should match the built-in sample.
5. Replace the uploaded file with `data\invalid_rows_demo.csv`.
6. Inspect Data quality: 11 input rows, 6 excluded rows, 5 valid rows. This checks invalid dates, negative consumption, bad production, impossible hours and duplicate dates. A short-history warning is expected.
7. Return to 90-day sample and restore defaults before recording/presenting.

## 6. Run the automated checks

Open Command Prompt in the project folder and run:

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Expected: **Ran 12 tests ... OK**. Run the following to recreate sample exports:

```bat
.venv\Scripts\python.exe verify_sample.py
```

## 7. Prepare your final video link

A separately delivered MP4 walkthrough uses actual EnergyWatch screen captures with computer-generated English narration. It is not a recording of your own voice or face.

1. Watch the full MP4 and check the participant identity.
2. If your batch requires your face or personal explanation, record a short introduction/conclusion and combine it with the walkthrough, or record the supplied demo script yourself.
3. Upload the final MP4 to YouTube as Unlisted or to Google Drive with the viewer access required by your batch. Do not upload private factory data.
4. Test the link while signed out.
5. Edit README.md and docs/PROJECT_REPORT.md in Notepad; replace the video-link placeholders with the accessible link. Save as UTF-8.
6. Complete the participant-review declaration in PROJECT_REPORT.md truthfully.

Keep the MP4 hosted separately and place its link in the project. You do not need to include the MP4 in the GitHub folder.

## 8. Fork ICAI's repository

1. Sign in to your existing GitHub account.
2. Open https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2 .
3. Click Fork near the upper right.
4. Set Owner to your account, keep the repository name, then click Create fork.
5. Verify the address now starts with `github.com/YOUR-USERNAME/Capstone-Project---AICA-Level-2`.
6. If you already have a fork, open it and use Sync fork → Update branch if offered before adding your project.

A fork is your copy of the shared repository. A pull request proposes adding your project to ICAI's copy.

## 9. Create a submission branch

1. In your fork, open the branch dropdown, normally showing main.
2. Type `energywatch-capstone`.
3. Select the option to create that branch from main.
4. Confirm the branch selector shows energywatch-capstone.

## 10. Upload the project folder

1. In the extracted ZIP, use the folder named `AICA-L2B114-CA-CHHITIZ-JAISWAL-EnergyWatch` (or rename the folder containing app.py to that name).
2. Remove any `.venv`, `__pycache__`, `.DS_Store` or private files created while testing. Keep source, data, docs, tests, prompts, examples, launchers and requirements. Do not remove the bundled `.gitignore`.
3. In your fork's energywatch-capstone branch, click Add file → Upload files.
4. Drag the **whole named project folder** from File Explorer into the upload area. This preserves its subfolders. Do not upload the ZIP as the only file, and do not drag only the folder's contents into the shared repository root.
5. Inspect pending paths: every file should begin `AICA-L2B114-CA-CHHITIZ-JAISWAL-EnergyWatch/`.
6. Enter commit message: `Add EnergyWatch capstone — CA Chhitiz Jaiswal, Batch L2B114`.
7. Commit directly to the energywatch-capstone branch.
8. Open the uploaded folder and verify README.md, app.py, data, docs, tests and examples are present.

The web uploader supports at most 100 files per upload and 25 MiB per file. This source package is below those limits; keep the MP4 hosted separately. Do not change the shared root README or other participants' files.

## 11. Create the pull request to ICAI

1. In your fork, use Contribute → Open pull request, or Compare & pull request if shown.
2. Confirm **base repository** = `The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2`, **base branch** = main (unless your batch specifies another).
3. Confirm **head repository** = your fork, **compare branch** = energywatch-capstone.
4. Inspect Files changed. Only your named project folder should appear.
5. Use this title:

`AICA L2B114 — CA Chhitiz Jaiswal — EnergyWatch`

6. Use this description, inserting the actual video link and your own Windows test result:

> Individual capstone: EnergyWatch, a Python dashboard for production-adjusted energy consumption anomaly review.
>
> Participant: CA. CHHITIZ JAISWAL; membership number: 304409; batch: AICA - L2B114 - COE KOLKATA.
>
> Includes source code, setup instructions, project report, prompts, 90-day synthetic dataset, example outputs, user guide and validation evidence.
>
> Demo: [insert accessible video link].
>
> Validation on my Windows PC: [insert actual result]. Development checks: 12 passed; all five planted sample anomalies detected with no false positives. No real factory/client data or API keys included.

7. Click Create pull request.
8. Save the PR URL and number. An open PR records your proposal; ICAI maintainers control review/merging.
9. Complete any additional batch form submission and include the video/GitHub links as requested. A PR does not by itself establish assessment completion.

## Reference instructions checked

- GitHub fork guide: https://docs.github.com/en/pull-requests/how-tos/work-with-forks/fork-a-repo
- GitHub file upload guide: https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository
- GitHub PR from fork guide: https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/creating-a-pull-request-from-a-fork

Follow current batch instructions where they differ from this suggested workflow.

## Repository clarification

The target above was updated to the repository supplied by the participant in this chat. Its root README and SUBMISSION_STEPS.md describe another participant’s project; the latter still links to the older aiinicai repository. Treat those participant files as examples, not definitive committee-wide instructions. Use the destination provided by your batch and confirm the base repository before opening the PR.
