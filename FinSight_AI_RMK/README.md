# FinSight AI – Intelligent CFO Assistant

**ICAI AICA Level 2 individual capstone | RMK | Submission edition | 1 January 2027**

FinSight AI is a Windows-first desktop decision-support application for Chartered Accountants and finance teams. It validates a structured Excel workbook, independently calculates financial indicators, evaluates configurable illustrative risk thresholds, models simple scenarios, and optionally sends verified figures to Gemini for interpretation. The CA reviews the narrative before approving PDF/Excel exports or an optional n8n webhook.

**Core control: Python calculates. AI interprets. The Chartered Accountant validates.**

## Quick start (Windows)
1. Extract the ZIP to a short path (e.g. Documents); open the extracted FinSight_AI_RMK folder.
2. Install Python 3.11 or 3.12 if not already available. Run `setup_windows.bat` once (Internet access required to install dependencies).
3. Double-click `run_finsight.bat`. Select **Load sample**. No API key required.
4. Review Dashboard, Validation, Statements, Ratios, Common size, Working capital, DuPont, Risk, and What-if tabs.
5. To use Google Gemini, close the app and run `run_with_gemini.bat`; paste the key into the hidden prompt. The key stays in the process environment and is never written to the project files. Choose an AI role and click **Ask Gemini** after reviewing the consent prompt. Leave the model blank to discover an available Gemini text model, or enter your own model ID. Alternatively run `.venv\Scripts\python.exe FinSight_Gemini_Connect.py` from the extracted folder to use the masked graphical key/model test and launch utility.
6. In **AI & review**, independently verify and edit the narrative. Click **Approve reviewed note** only after review.
7. Use **Export** to create the PDF and Excel analysis. Optionally configure n8n using `n8n_workflow.json` (see docs).
8. Run `test_windows.bat` to verify the source tests. To build a Windows executable, run `build_windows.bat`, then test `dist/FinSight_AI/FinSight_AI.exe`. Distribute the entire onedir folder, not the EXE by itself.

## Architecture
- Excel input: openpyxl; explicit zeros; required numeric cells; three years FY 2023–24 to FY 2025–26 plus opening balance sheet.
- Deterministic engine: Python arithmetic, full precision until display, accounting equation, cash, reserves and PPE reconciliation. The supplied Validation_Checks tab is not trusted; the engine calculates independent checks.
- Desktop: CustomTkinter root when installed, standard themed tkinter widgets, Matplotlib charts.
- AI: Gemini REST endpoint via standard-library urllib; role-specific instructions, explicit transmission consent, optional model discovery, offline deterministic narrative; no AI calculations or actions. AI claims are not automatically certified by the program.
- Report: ReportLab PDF and openpyxl Excel, with a CA approval gate.
- Automation: approved JSON via optional n8n webhook; demo workflow includes a disabled email node requiring local configuration.
- Packaging: PyInstaller Windows onedir build script. No API key, client data or real credentials in the repository.

## Example findings
Fictional Zenith Precision Components, INR lakhs:
| Metric | FY 2023–24 | FY 2024–25 | FY 2025–26 |
|---|---:|---:|---:|
| Revenue | 5,000 | 5,800 | 6,800 |
| EBITDA margin | 20.00% | 17.24% | 13.24% |
| PAT | 525 | 480 | 345 |
| Cash conversion cycle (days) | 65.07 | 74.85 | 88.97 |
| Operating cash flow | 705 | 490 | 260 |
| Free cash flow | 105 | -110 | -260 |

Potential release from reducing receivable days by 15 in FY 2025–26: INR 279.45 lakh; independent estimates, not commitments or forecasts.

## Validation and limitations
`python -m unittest discover -s tests -v` executes the automated tests. The test master has 46 metrics across three periods (138 comparisons including one intentionally unavailable first-year growth comparison); tolerance 0.0001, all passed. 76 checks on the sample pass. See docs/Test_Results.txt. Automated tests mock external network calls. On the participant’s Windows machine the GUI, sample, Gemini connection and AI narrative, approved PDF/Excel exports, n8n test webhook and delivery of the report by Gmail to the participant’s mailbox were demonstrated or reported successful. See docs/Live_Acceptance.md. The Windows executable build itself was not verified; use the tested source launcher or build locally. Live integrations require your own credentials. The calculations use standard Python and openpyxl rather than pandas because the fixed template does not require a dataframe layer. NumPy is a Matplotlib dependency. The UI falls back to standard tkinter if CustomTkinter is unavailable.
The sample is synthetic. The model assumes no disposals, no share capital movements, no noncash debt flows, and no deferred tax; expenses and balances other than reserves are nonnegative. Other current assets are excluded from the quick ratio by the formula contract. Ratios with invalid denominators are unavailable. Thresholds are illustrative, not industry norms. Cash-flow classification follows the supplied sample (interest paid in financing). Model does not provide audit assurance, investment recommendations, automatic AI verification, or general-purpose accounting ingestion. Do not send confidential client data to third parties without specific permission, appropriate controls and review.

## Files
- `app.py`, `engine.py`, `services.py`: application and independent calculation/report modules
- `data/`: original SRS, blank template, synthetic Excel sample, and formula test master
- `tests/`: automated unit and acceptance suite
- `docs/`: test log, prompt definitions, live acceptance notes and evaluation guide
- `examples/`: approved PDF and Excel exports using the fictional sample (offline note)
- `presentation/`: PowerPoint demonstration deck
- `FinSight_Gemini_Connect.py`, `FinSight_Gemini_Diagnostic.py`: optional masked Gemini connectivity utilities
- `n8n_workflow.json`: original importable inactive SMTP demo template
- `n8n_workflow_gmail_template.json`: credential-free inactive Gmail configuration template reconstructed from the successful demo; not a live account export or independently tested import
- `*.bat`: setup, run, test and build scripts
- `requirements.txt`: dependencies

Presentation deck is included in the project; the edited video is hosted separately as required by ICAI.

ICAI submission (AICA Level 2 Ver 8.0 p.6 and Annexure D pp.25–28):
- Target: https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2
- Mandatory evaluation form: https://forms.gle/cucnBGn34bVHFaxt9
- Video: face plus technical demo, unlisted YouTube or MP4 on Google Drive with accessible link.
- Course completed 23 December 2026; submit the mandatory form once the project PR and accessible video links are available.
