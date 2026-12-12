# FinInsight — Corporate Financial Intelligence & Peer Benchmarking Platform

An offline Python + Streamlit + Plotly application built for Chartered Accountancy & Financial Analysis teams to parse multi-year corporate Annual Reports (digital & scanned PDFs), normalize Schedule III financials (Balance Sheet, Statement of Profit & Loss, and Cash Flow Statement), persist data in SQLite, compare peer companies, and export management-ready deliverables with **zero external AI API keys**.

## Key Capabilities
- **Multi-Year Annual Report Ingestion (1–5+ PDFs):** Auto-locates Schedule III financial statements in full MCA/company website Annual Reports, defaults to **Consolidated** (with a toggle for **Standalone**), and supports scanned PDFs via local offline **RapidOCR** (`rapidocr` + `onnxruntime`/`openvino`, with automatic **Windows Native Offline OCR** fallback on Windows 10/11).
- **Offline AI Line-Item Mapping:** Uses `scikit-learn` TF-IDF cosine similarity + `rapidfuzz` fuzzy matching + a self-learning SQLite `label_memory` table to standardize varied account names.
- **Management Decision Dashboard:** Covers Profitability, 3-Step DuPont Analysis, Liquidity/Solvency, Cash Conversion Cycle (`DIO + DSO - DPO`), Earnings Quality (`CFO / PAT`), Corporate Altman Z''-Score, and prioritized Management Attention Alerts.
- **Peer Benchmarking:** Add multiple peer companies into SQLite for radar scorecards, indexed growth trends, ROCE vs. Margin positioning, and peer median variance matrices.
- **Dual Exports:** Downloads a **live-formula Excel workbook (`.xlsx`)** and a **100% offline standalone interactive HTML dashboard (`.html`)**.

## Quick Start (Auto-Installs Dependencies on First Run)
**Windows (double-click):** Double-click `START_APP.bat`

**Or via Command Prompt / Terminal:**
```bash
python run.py
```

1. On first run, `run.py` automatically installs any missing Python packages and launches the dashboard in your browser.
2. Click **Load 5-Yr Demo Dataset (3 Peers)** in the sidebar for an instant walkthrough, or upload your own corporate Annual Report PDFs in Tab 1.
