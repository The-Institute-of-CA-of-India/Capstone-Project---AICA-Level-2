# GST IntelliScrutiny AI
### AI-Powered GST Scrutiny, Reconciliation and Litigation Assistance System
**Version 3.0 – Capstone Edition** · *From GST Notices to Intelligent Responses*

AICA Level 2 (ICAI) – Batch 113 – Individual Capstone Project  
Developed by **CA Sumit Notani**, Sumit Notani and Associates

> Educational prototype prepared for the ICAI AICA Level 2 Capstone. It is not approved or endorsed by ICAI.
> All demonstration data is synthetic. Every output is a draft for professional review.

---

## What it does
GST IntelliScrutiny AI helps a Chartered Accountant handle a GST scrutiny notice end to end:

| # | Module | What it does | AI / technology |
|---|--------|--------------|-----------------|
| 1 | Dashboard | Case cards, discrepancy and reconciliation charts. All figures come live from the engine | Streamlit, Plotly |
| 2 | AI Notice Analyzer | Upload an ASMT-10 / DRC-01A / DRC-01 / DRC-07 PDF, extract the text, classify the notice, extract particulars and issues, then edit and verify them | PyMuPDF/pypdf, regex document intelligence, **Gemini (P02–P04)** |
| 3 | Reconciliation Engine | GSTR-1 vs GSTR-3B liability and GSTR-3B vs GSTR-2A/2B ITC, head-wise, with evidence-gated adjustments and validation flags | Python **Decimal** (deterministic), Pandas; Gemini explains only (P05) |
| 4 | Legal Research (RAG) | TF-IDF retrieval over a curated knowledge base, filtered by financial year, followed by a source-grounded Gemini answer with [S1] citations | scikit-learn, **Gemini (P06–P07)** |
| 5 | AI Reply Generator | Issue-wise draft reply in 13 parts. Built-in checks catch untraceable amounts, risky phrases and a missing disclaimer, and an optional AI verification pass is available | **Gemini (P08, P09)**, offline template fallback |
| 6 | Reports & Export | Editable Word reply (requires review confirmation), Excel reconciliation, PDF analysis report | python-docx, OpenPyXL, ReportLab |

Without a Gemini API key, reconciliation, PDF extraction, legal retrieval, the template reply and all exports still work.

## Demonstration case (synthetic)
ABC Trading Enterprises (fictional) – ASMT-10 – FY 2023-24. The results below are **computed by the engine** from `Sample_Inputs/sample.csv`:

| Particulars | Outward liability | ITC | Total |
|---|---:|---:|---:|
| Gross discrepancy | ₹1,50,000 | ₹85,000 | ₹2,35,000 |
| Verified reconciling adjustments | ₹1,40,000 | ₹70,000 | ₹2,10,000 |
| Unresolved discrepancy | ₹10,000 | ₹15,000 | ₹25,000 |

Reconciled: **89.36%** · Unresolved: **10.64%**. The ₹10,000 rate-difference explanation has no verified evidence yet, so the engine **does not count it**. The ₹25,000 unresolved difference is **not** treated as a determined liability.

## Quick start (Windows)
1. Install **Python 3.11, 3.12 or 3.13** from python.org and tick **"Add python.exe to PATH"**.
2. Extract the ZIP, open `Application`, and double-click **`install.bat`** (one time, needs internet).
3. Double-click **`run_app.bat`**. The browser opens at **http://127.0.0.1:8501**.
4. Optional, for AI features: open **⚙️ API Settings**, paste a Gemini API key (free from https://aistudio.google.com/apikey), choose the model `gemini-3.5-flash-lite`, tick the confirmation, and click **Test connection**.

Manual alternative from inside `Application`:
```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
Run the automated tests with `run_tests.bat`, or `python -m pytest Tests -v` from the project root.

## Folder structure
```
GST_IntelliScrutiny_AI/
├── README.md
├── Application/        app.py, engine.py, notice_parser.py, legal_rag.py, gemini_client.py,
│                       workflows.py, reports.py, prompts.py, knowledge.json, generate_samples.py,
│                       requirements.txt, install.bat, run_app.bat, run_tests.bat, .streamlit/config.toml
├── Sample_Inputs/      sample_notice.pdf, sample.csv, sample_evidence_references.csv
├── Sample_Outputs/     sample_output.xlsx, sample_reply.docx, sample_report.pdf
├── Documentation/      Project report, prompts, user manual, testing report, UAT checklist,
│                       ethics, compliance matrix, ICAI submission guide, video script, presentation
└── Tests/              test_gst_intelliscrutiny.py, streamlit_stub.py
```

## Responsible AI
Synthetic data only. API keys are held in memory and never saved. External AI processing is disclosed and needs your confirmation. GSTIN, PAN, e-mail, phone and taxpayer name are masked before anything is sent. Uploaded text is treated as untrusted data. Exported cells are protected against formula injection. Figures come from the deterministic engine, never from the AI. Nothing is filed automatically, and the final export needs a professional review confirmation. See `Documentation/Ethics_and_Confidentiality.md`.

## Troubleshooting
| Problem | Fix |
|---|---|
| `python` is not recognised | Reinstall Python with "Add to PATH", or use `py -m pip …` / `py -m streamlit …` |
| Browser does not open | Open http://127.0.0.1:8501 yourself |
| Port 8501 busy | `python -m streamlit run app.py --server.port 8502` |
| PyMuPDF fails to install | The app falls back to `pypdf` automatically |
| "Invalid API key" / "Quota exhausted" | Check the key in AI Studio, wait a minute, or try `gemini-3.5-flash-lite` |
| Scanned notice shows no text | OCR is not included. Paste the text into the manual text box |

## Limitations
Text PDFs only (no OCR). The knowledge base holds curated research summaries, not verbatim statute or case law. There is no GST-portal JSON import, no interest, penalty or limitation calculator, and it runs for a single local user. AI output can be wrong, so professional verification is mandatory.
