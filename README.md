# 26AS Reconciliation Studio — ICAI AI Level 2 Capstone

Windows desktop prototype for comparing structured Form 26AS/AIS transaction data with books/TDS ledger data. It combines deterministic reconciliation, PDF extraction with mandatory human verification, optional OCR, and AI-assisted exception explanations through OpenAI API or a local Ollama model.

## Stage 2: PDF extraction and review
- Imports text-based PDFs using PyMuPDF and extracts page-level text.
- Attempts OCR on image-only pages when Tesseract OCR is installed and configured.
- Produces conservative heuristic row suggestions only where multiple identifiers, a section, date and amounts appear on one extracted line.
- Opens a review window with source page and original extracted line; double-click values to edit.
- Supports manual row entry, approval of selected rows, and import of approved rows only.
- Retains extracted page text and warnings for traceability.
- **Important:** This is not a certified Form 26AS parser. Layouts differ, text extraction may split table columns, and the current heuristic may misidentify amount roles. Verify every field against the original PDF. No candidate is reconciled until approved.

### OCR setup
Install Tesseract OCR separately on Windows and ensure `tesseract.exe` is on PATH. Python packages Pillow and pytesseract are installed through requirements. OCR is optional; scanned pages are flagged when OCR is unavailable.

## Stage 3: AI assistance
- Provider modes: `hybrid`, `openai`, and `local`.
- Hybrid tries local Ollama first, then OpenAI (if configured), then a deterministic rule-based review note.
- OpenAI uses the Responses API. Set `OPENAI_API_KEY` in Windows environment variables; do not hard-code keys in source or package them into the executable.
- Local mode uses an Ollama server at `http://localhost:11434` by default. Install Ollama separately and pull a model, e.g. `ollama pull qwen2.5:7b`. Change the model/endpoint in AI Settings.
- PAN, TAN and party name are redacted before AI requests by default. AI is advisory and must not calculate tax, alter matching, or replace CA review. API usage may incur charges.

## Local database
SQLite database: `%USERPROFILE%\Documents\26AS_Capstone\capstone.db`. It stores audit events, PDF import/review counts, reconciliation run summaries/results and AI settings. The database is local and unencrypted; apply Windows device encryption/BitLocker and controlled user access. Do not store confidential client records on an unsecured device. Back up the database securely.

## Run on Windows 11
1. Install Python 3.11 or later.
2. Double-click `INSTALL_AND_RUN.bat`, or run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   py -m pip install -r requirements.txt
   py app\main.py
   ```
3. Import Form 26AS PDF, review/edit suggested rows, approve verified rows, and import approved rows.
4. Import books Excel/CSV and run reconciliation.

## Structured input columns
Recommended columns: `pan`, `tan`, `party`, `section`, `date`, `gross_amount`, `tds_amount`, optional `source_id`. Common aliases are recognised by the reconciliation engine.

## Build Windows executable
Run `BUILD_EXE.bat` on Windows after installation. PyInstaller output will be in `dist`. Tesseract is a separate Windows installation and is not bundled by this script. Keep the OpenAI API key outside the executable. Test the packaged executable on the target Windows 11 system before distribution.

## Tests
```powershell
.venv\Scripts\activate
py -m unittest discover -s tests -v
```

## Project structure
- `app/main.py`: Tkinter desktop UI and PDF verification workflow
- `app/importers.py`: PDF extraction, optional OCR, structured file intake
- `app/reconciliation.py`: deterministic matching and exception classification
- `app/ai_assistant.py`: OpenAI, local Ollama and rule-based review notes
- `app/storage.py`: SQLite audit, settings and reconciliation history
- `sample_data/`: synthetic demonstration data
- `tests/`: automated tests
- `docs/`: capstone report, abstract, presentation and viva notes

## Limitations and professional safeguards
This is a capstone prototype, not a certified tax-compliance product. Extraction is a review aid and requires human approval. The deterministic engine's matching tolerances and field mapping should be validated against firm-specific data. AI explanations are suggestions only. A CA must verify source statements, Form 16A, ledger entries, amendments, accounting periods and applicable law before action.
