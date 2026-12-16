# EnergyWatch

**Python-based energy consumption anomaly dashboard for a single factory or site.**

AICA Level 2 individual capstone submission package. Author: **CA. CHHITIZ JAISWAL** · Membership number: **304409** · Batch: **AICA - L2B114 - COE KOLKATA**.

Upload daily electricity and production readings, compare actual use against an explainable baseline, investigate unusual days, and export the findings. No API key or external AI service is required.

For Windows setup and guided submission, start with [Windows and GitHub steps](docs/WINDOWS_AND_GITHUB_STEPS.md).

## Quick start

Install Python 3.11 or 3.12. Open a terminal in this folder:

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed in the terminal, normally http://localhost:8501. The 90-day synthetic sample loads by default. Stop the server with Ctrl+C.

Alternatively, double-click `run_windows.bat` on Windows, or run `bash run_mac_linux.sh` on macOS/Linux. These launchers install dependencies into a project-local virtual environment; initial setup needs internet. Analysis itself does not need an external service. A browser is the interface; application logic is Python.

## Features

- CSV/XLSX upload with column mapping; first worksheet only; 10 MB limit.
- Strict daily data validation, visible excluded rows and missing-date reporting.
- Consumption, cost, production, weighted energy intensity and anomaly KPIs.
- Interactive actual/expected/threshold chart, production chart, intensity chart and energy-versus-production plot.
- Robust production-adjusted baseline; median fallbacks; separate idle-day baseline.
- Adjustable statistical sensitivity, percentage tolerance, flat tariff and display period.
- Investigation register with actual, expected, excess kWh, cost estimate and reason.
- Optional historical reference upload; filtering does not refit the baseline.
- Five-sheet Excel export, daily CSV and Markdown investigation report.

## Input

Required: `date` (YYYY-MM-DD), `energy_kwh` (daily consumption, not cumulative meter reading).
Recommended: `production_units` (same unit and comparable product mix throughout).
Optional: `operating_hours` (0–24) and `notes`.

Use one row per date for one site. Consolidate shifts or machines before upload. See [Data dictionary](docs/DATA_DICTIONARY.md) and [User guide](docs/USER_GUIDE.md).

## Method in brief

On operating days, fit energy = fixed load + variable load × production with iterative residual trimming. Fall back to median intensity if the fit is implausible or production variation is insufficient. Without production, use median daily energy. Idle days have a separate median baseline if at least three idle reference days exist.

Flag when actual exceeds expected plus the **greater** of sensitivity × robust residual scale and percentage × expected. Excess cost on flagged days is `(actual − expected) × flat tariff`. It is an investigation estimate, not verified wastage or guaranteed savings. See [Methodology](docs/METHODOLOGY.md).

This is explainable statistical anomaly detection, not a trained deep-learning model or an LLM. AI assistance was used to develop the code and documentation; the application makes no generative AI calls. Describe that distinction accurately when presenting it.

## Sample and validation

`data/sample_90_days.csv` contains 90 fictional daily records from 1 September to 29 November 2026. Five anomalies are deliberately planted. Labels are in `sample_ground_truth.csv`, not used as model inputs. `generate_sample.py` reproduces the data with seed 42.

```bash
python -m unittest discover -s tests -v
python verify_sample.py
```

Default settings detect all five planted anomalies with no false positives on this synthetic sample. This is a demonstration result, not evidence of accuracy on real factory data. [Validation evidence](docs/VALIDATION.md) explains the checks. Sample exports are in `examples/`.

## Repository contents

| Path | Purpose |
|---|---|
| `app.py` | Streamlit interface |
| `energywatch/analysis.py` | Validation, baselines, calculations, exports |
| `data/` | Sample, truth labels, template and invalid-input demo |
| `examples/` | Reproducible output workbook, CSV, report and metrics |
| `tests/` | Analysis and Streamlit application tests |
| `docs/PROJECT_REPORT.md` | Capstone project summary/report |
| `docs/USER_GUIDE.md` | Setup, usage and troubleshooting |
| `docs/METHODOLOGY.md` | Baseline, thresholds, assumptions and limitations |
| `docs/VALIDATION.md` | Test evidence and synthetic-data evaluation |
| `docs/DEMO_SCRIPT.md` | Demonstration script and presentation outline |
| `docs/SUBMISSION_CHECKLIST.md` | Final personalisation and GitHub steps |
| `prompts/BUILD_PROMPTS.md` | Requirements/prompt record and AI contribution |

## Before submission

Replace the author/membership/batch placeholders in this README and report. Record your demonstration and insert its link below. Review the code and outputs yourself, follow your batch's current submission instructions, and add only your project folder to the ICAI repository. Do not change other participants' files or the shared root README.

- Demo video: **[Insert accessible YouTube unlisted / Google Drive link]**
- Live app (optional): **[Insert if deployed]**

No confidential client or factory data is included. There is no login, cloud database, automated email, live meter integration, root-cause diagnosis or verified Windows executable in this prototype.
