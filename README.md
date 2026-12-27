# 🛡️ Red-Team Financial Analyst

**Production-ready desktop & web FinTech application** built for Indian Chartered Accountants, Investment Committees, Credit Analysts, and Corporate CFOs. Performs **adversarial forensic red-teaming**, **auto-switching Ind AS / Indian GAAP (AS) compliance screening**, **MCA / ROC charge reconciliation**, and **5-year FCFF DCF valuation** for **both Listed and Private Limited Indian companies**.

---

## ✨ Key Capabilities

1. **Dual-Entity Architecture (Listed & Private Limited):**
   - **Listed Company (Ind AS):** Built-in offline demo (*Apex Infra & Chemicals Ltd.*), live NSE/BSE ingestion via `yfinance` (e.g., `RELIANCE.NS`, `TCS.NS`, `KOTHARIPET.NS`) with graceful fallback, and client Excel/CSV/PDF upload.
   - **Private Limited Company (AS / Ind AS):** Built-in offline demo (*Deccan Precision Components Pvt. Ltd.*, Net Worth < ₹250 Cr), 1-click **Downloadable Standardized Excel Input Template (`.xlsx`)** with pre-labeled `Balance_Sheet`, `PnL`, `Cash_Flow`, and `ROC_Charges` tabs for Tally / AOC-4 data, and client file ingestion.

2. **Adversarial Red-Teaming & Forensic Engine (`core/forensics.py`):**
   - **Beneish M-Score** (8-variable earnings manipulation check; flags `> -1.78`).
   - **Cash-Flow-to-PAT Divergence** (flags 3-year cumulative `CFO / PAT < 0.80x`).
   - **Receivables vs. Revenue Growth Gap** (`> +15%`), **Inventory Bloat**, **Sloan Accruals Ratio**, **Related Party Transactions (`> 10%` Revenue)**, and **Contingent Liabilities**.
   - **Listed-Specific:** Original **Altman Z-Score** (Market Cap), **Promoter Share Pledge Risk**, and Other Income earnings quality.
   - **Private-Specific:** Automatic switch to **Altman Z'-Score** (Book Value of Equity), **Director / RPT Unsecured Loans (`> 25%` Net Worth — DPT-3 & Sec 185/186)**, **Cash vs. Working Capital Borrowing Anomaly**, and **MSME / Creditor Stretch (`DPO > 90 days` — Sec 43B(h) disallowance risk)**.

3. **Auto-Switching Ind AS / Indian GAAP (AS) Scanner & MCA / ROC Mapper (`core/indas_mca.py`):**
   - Automatically applies **Indian GAAP (AS 9, AS 18, AS 19, AS 22, AS 28, AS 29)** when `Private Limited` AND audited `Net Worth < ₹250 Cr`; switches to **Ind AS (Ind AS 115, 109, 116, 24, 36)** for Listed entities or `Net Worth ≥ ₹250 Cr`.
   - Reconciles **Total Open MCA ROC Charges vs. Reported Balance Sheet Secured Debt**, surfacing unfiled Form CHG-4 satisfactions, stale charges, and unreported NBFC borrowings.

4. **Interactive 5-Year FCFF DCF Valuation & Sensitivity (`core/valuation.py`):**
   - Live sliders for Revenue Growth, Target EBITDA Margin, Tax Rate (default `25.17%` under Sec 115BAA), Capex %, WACC %, and Terminal Growth Rate %.
   - **Listed Mode:** Enterprise Value, Equity Value, Intrinsic Value / Share, and **Margin of Safety %** vs. CMP.
   - **Private Mode:** **DLOM (Discount for Lack of Marketability)** slider (default `20%`), Pre-DLOM Equity Value, Post-DLOM Fair Value, and **Fair Value per Equity Share** (Rule 11UA / FEMA review).
   - **Bear / Base / Bull** summary table and **2D Plotly Heatmap** (WACC vs. Terminal Growth Rate).

5. **Adversarial Red-Team Memo & Boardroom Exports (`core/llm_redteam.py`, `core/exporter.py`):**
   - Structured Bull Case, Bear / Forensic Rebuttal, and Top 10 Tough Questions for Management / Audit Committee via **Rule-Based Offline CA Engine (Default)** or optional **Google Gemini / OpenAI / Local Ollama**.
   - **Excel Workbook (`.xlsx`):** Multi-sheet (`Executive Summary`, `Forensic Flags`, `ROC Reconciliation`, `DCF Valuation`) with live Excel formulas (`SUM`, `SUMIF`, `COUNTIF`, CAGR, and full formula-driven DCF).
   - **Executive PDF Report (`.pdf`):** Pure-Python `reportlab` boardroom report with zero external binary dependencies.

---

## 📁 Project Structure

```text
├── app.py                  # Main Streamlit dark-navy executive CFO dashboard
├── run_app.py              # PyInstaller launcher (free TCP port + browser auto-open)
├── build_exe.py            # Automated PyInstaller --onedir build script
├── requirements.txt        # Pinned minimal Python dependencies
├── .gitignore              # Excludes .venv/, build/, dist/, *.spec, caches, .env
├── .streamlit/
│   └── config.toml         # Dark-navy executive theme configuration
├── core/
│   ├── data_loader.py      # Demo datasets, yfinance, Excel/CSV/PDF ingestion & template generator
│   ├── forensics.py        # Deterministic forensic & red-teaming engine
│   ├── indas_mca.py        # Auto-switching Ind AS / AS scanner & MCA ROC mapper
│   ├── valuation.py        # 5-Year FCFF DCF, Bear/Base/Bull, DLOM & 2D sensitivity matrix
│   ├── llm_redteam.py      # Offline rule-based & Gemini/OpenAI/Ollama memo generator
│   └── exporter.py         # Formula-driven Excel (.xlsx) & ReportLab PDF (.pdf) exporters
└── sample_data/            # Ready-to-upload sample Excel/CSV financials & ROC Charge CSVs
```

---

## 🚀 Quick Start (Web / Development Mode)

```bash
# 1. Create & activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch the Streamlit CFO Dashboard
streamlit run app.py
```

---

## 📦 Building the Standalone Desktop Executable (PyInstaller `--onedir`)

Install PyInstaller into your active `.venv` and run the automated build script:

```bash
pip install pyinstaller
python build_exe.py
```

- **On Windows 11:** Generates `dist/RedTeamFinancialAnalyst/RedTeamFinancialAnalyst.exe`.
  Double-click `RedTeamFinancialAnalyst.exe` (or run it from terminal). It allocates a free localhost TCP port, launches Streamlit cleanly, logs startup diagnostics to `app_startup.log`, and opens your default browser automatically.
- **On Linux / macOS:** Generates `dist/RedTeamFinancialAnalyst/RedTeamFinancialAnalyst`.

> **Note:** PyInstaller builds native executables for the host OS it runs on. To produce the Windows `.exe`, run `python build_exe.py` on Windows 10/11.
