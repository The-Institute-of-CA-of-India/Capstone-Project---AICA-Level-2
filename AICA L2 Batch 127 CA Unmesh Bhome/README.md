# Proposal Management Tool — AICA Level II capstone

**CA Unmesh Bhome · Batch 127, Muscat · Build #7**

A fictional-data commercial workflow prototype for a professional services practice. It brings client/group master data, inquiry intake, fee planning, submission, revisions, competitor intelligence, reminders and outcomes into a single browser-based register. Claude helped formulate requirements; ChatGPT supported design, development, debugging and testing. The running application uses deterministic business rules, not a live language model.

## Quick start (Windows)
Install Python 3.10 or later and ensure `python` is available in CMD. Extract the whole folder. Open CMD in this directory.

```cmd
python -m pip install -r requirements.txt
python run_app.py
```

Open http://127.0.0.1:8767 in Chrome or Edge. Keep the terminal open; stop with Ctrl+C. Alternatively run `INSTALL.bat` once, then `START.bat`.

**Demo-only credentials:** `admin`, `partner`, `partner2`, `manager`, `manager2`, `user`, `user2`; password for all: `AicaDemo!2026`. Never reuse this password for a real installation. The app seeds its own fictional database at `data_5/aica.sqlite` on first launch. This legacy folder name is deliberate to preserve the previous user's Build 5–7 database compatibility. The distributed submission contains no live database.

## Demonstration
Create a verbal inquiry without a file; save to automatically open Commercial Planning. Enter available numbers, save a draft, submit, record a revision and discussions, and capture outcome. Review the dashboard, manager workload, reminders and Reports (advanced proposal register). Use exports on the right. See [User manual](Documentation/User_Manual.md) and [video script](Demonstration/Video_Script.md).

## Package index
- `run_app.py`: unchanged Build 7 application; embedded current CSS/JS served by Python. External `ui.css` and `ui.js` retained for compatibility/history; they are not the authoritative current UI.
- `requirements.txt`, launchers: local execution.
- `tests/`: isolated regression suite; run `python -m unittest discover -s tests -v`.
- `Presentation/`: PowerPoint and PDF.
- `Documentation/`: builder prompt, AI discussion record, manual, architecture, results and checklist.
- `Sample_Data/`: CSV extracts of fictional seed data (reference only, not an implemented import feature).
- `Sample_Reports/`: actual filtered exports from Build 7.
- `Screenshots/`: Chromium renderings of actual authenticated HTTP responses; not evidence of live click-through.
- `Demonstration/Video_Link.md`: pending owner recording and upload.

## Validation and limits
11/11 regression tests passed on a fresh isolated database. Additional filtered export checks passed. Live Chromium navigation in the packaging environment was blocked; Windows UAT and new Build 7 interactive controls remain pending. See [test record](Documentation/Test_Results.md) and [limitations](Documentation/Known_Limitations.md). Localhost only; no public hosting, no live client data, no live AI service, no production security claim.
