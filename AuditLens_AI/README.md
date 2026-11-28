# AuditLens AI — AICA Level 2

## Quick start (Windows)
1. Extract the complete ZIP into a local folder. Keep `Sample_Ledger.xlsx` beside `auditlens.py`.
2. Install Python 3.11 or 3.12 (64-bit) from https://www.python.org/downloads/ if not already installed. Include Tcl/Tk and PATH.
3. Double-click `START_AUDITLENS.bat`. The first run creates a local virtual environment and installs dependencies if missing; internet is needed for that installation. Subsequent runs operate offline.
4. Click **Load demo ledger**, then **Run scrutiny**. Open **Transaction review**, select High, search, and double-click a transaction. Export working papers to a new Excel file.
5. For your own ledger, use the column headings in `Sample_Ledger.xlsx`, on the first worksheet or a worksheet named `Ledger`. Use ISO dates YYYY-MM-DD and signed INR amounts. Unique IDs are required. Invoice No and Narration may be blank. The application does not connect directly to an ERP.

Manual alternative (PowerShell or Command Prompt, in the extracted folder):
```
python -m pip install -r requirements.txt
python auditlens.py
```

## Files
- `auditlens.py` — complete desktop app and backend
- `Sample_Ledger.xlsx` — 10,000 synthetic rows, 80 known rule expectations, seed 42
- `Demo_Working_Papers.xlsx` — actual exported result for demo
- `Project_and_Presentation_Notes.docx` — explanation, setup, methodology, 5-minute script, limitations
- `Test_Results.txt`, `test_auditlens.py`, `gui_smoke.py` — actual regression and GUI tests
- `generate_sample.py` — seed-based data generation logic; returns rows and truth (not a standalone Excel creator)

## Test
`python -m unittest -v test_auditlens`
`python gui_smoke.py` (requires a graphical display; test screenshot path may be unavailable on Windows, which does not affect the test). Linux headless: `xvfb-run -a python gui_smoke.py`.

Verified with Python 3.13.5 in a Linux container; exact tested direct dependency versions are pinned and listed in Test_Results.txt. Python 3.11/3.12 are recommended for Windows setup but were not separately tested. Windows BAT was reviewed but not executed on Windows. Report and risk output may differ slightly across dependency versions; the planted deterministic checks should remain stable. Anomaly flags do not prove fraud; the score is a heuristic priority, not a probability.
