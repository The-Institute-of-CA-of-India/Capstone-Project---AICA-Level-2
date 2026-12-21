<p align="center"><img src="assets/nyayasim_hero.svg" width="360" alt="NyayaSim"></p>

<h1 align="center">NYAYASIM</h1>
<p align="center"><b>AI-Powered Virtual Income Tax Appellate Tribunal</b><br>
<i>Prepare. Argue. Defend. Learn.</i><br><br>
Developed by <b>CA Manjunath M. Hegde</b><br>
Individual capstone project · AICA Level 2</p>

> 🎥 **Project video:** https://drive.google.com/file/d/1XcsTRmG8lWTRFxERdRC6uiTeH4zOBeQ8/view
>
> 📄 **Capstone report and presentation:** see the [`submission/`](submission/) folder.

> **Educational simulation only.** NyayaSim is not an authentic judicial proceeding, is not affiliated with any
> tribunal, government department or professional institute, and does not provide legal advice.

---

## 1. Introduction

NyayaSim lets a Chartered Accountant rehearse an income-tax appeal before a simulated Income Tax Appellate Tribunal
(ITAT). You upload the appeal record, the application prepares a case brief, and you then argue the appeal in person —
typing or speaking — before an AI **Judicial Member** and an AI **Accountant Member**, opposed by an AI
**Departmental Representative**. At the end the Bench pronounces a simulated, ground-wise order and you receive a
100-point evaluation of your advocacy.

## 2. Problem statement

Tax professionals usually prepare for ITAT hearings alone. There is rarely anyone to put the hard questions in
advance: *Where is the source of this credit? Why was this evidence not filed before the AO? Your submission does not
match the bank statement.* Mistakes about facts and weak answers are often discovered only at the hearing itself.

## 3. Objectives

1. Analyse appeal documents and prepare a structured, editable case brief with page references.
2. Provide a realistic, interactive hearing with three distinct courtroom personalities.
3. Detect contradictions between oral submissions and documentary evidence ("Catch My Contradiction").
4. Generate a reasoned simulated order and an objective advocacy scorecard.
5. Stay lightweight, transparent and cautious about legal accuracy.

## 4. Features

| Area | What is implemented |
|---|---|
| Case preparation | Case particulars form; multiple PDF / DOCX / TXT uploads with categories; manual paste; page-level extraction with `[DOCUMENT | PDF PAGE]` tags; scanned-PDF warnings; keyword search |
| AI case analysis | 16-point case brief (provisions, chronology, disputed additions table, grounds, AO/CIT(A) reasoning, contentions, evidence, gaps, inconsistencies, legal and procedural issues); editable before approval; section-wise summarisation for large records |
| Virtual courtroom | Courtroom header, judicial nameplates, active-speaker highlight, hearing-stage indicator, speech panel, case-file tabs, transcript, bench temperament (Accommodating / Professional / Intensive), hearing length (Quick / Standard / Extended) |
| Hearing actions | Submit Argument, Present Evidence (document + page with page image and text), Seek Clarification, Request Rejoinder, Conclude Arguments, Save Hearing |
| Catch My Contradiction | Deterministic Python fact rules + AI reasoning; cites the actual document and page; records the later correction |
| Simulated order | Reasoned order with ground-wise adjudication and five permitted outcomes; Word download in Bookman Old Style with a disclaimer header on every page |
| Advocacy scorecard | Seven criteria (100 marks), normalisation for non-applicable criteria, grade, radar chart, bars, strengths, weaknesses, factual errors and corrections, "What you could have said better"; Word download |
| Pressure Test My Case | Likely bench questions, weaknesses classified Critical / High / Moderate / Low, Revenue objections, missing evidence; Word download |
| Voice | Microphone recording (Streamlit `st.audio_input`) transcribed by Gemini and shown for correction; browser text-to-speech with distinct voice settings per participant, Play / Stop and adjustable rate |
| Save & resume | JSON export / import with validation; API key never included; local autosave with one-click recovery after an accidental browser refresh |
| Safeguards | Call limit per session, turn cap per hearing, JSON validation and retry, removal of invented page references, flagging of authorities not found in the record, prompt-injection fencing of document text |
| Offline mode | Clearly labelled, pre-written rule-based fallback for the demonstration case when no internet / API key is available |

## 5. Technologies used

Python 3.11+, Streamlit, custom CSS and original SVG artwork, PyMuPDF, python-docx, Google Gemini API through the
official `google-genai` SDK, Plotly, ReportLab (demo PDFs), python-dotenv, Streamlit session state, browser Web Speech
API, JSON. No Docker, React, FastAPI, LangChain, vector database, SQL server or local AI model is used.

## 6. Role of Python

Python is the "court master": it reads documents page by page, stores the hearing state, decides whose turn it is
and which hearing stage applies, runs the deterministic fact checks, builds each prompt, validates every AI reply
(speaker, stage, page references, citations), computes the normalised score and grade, and produces the Word files.

## 7. Role of artificial intelligence

A **single** Gemini model is used. For each task Python sends role-specific instructions and asks for a JSON answer:
case brief, one courtroom statement per hearing turn, the simulated order, the scorecard, the pressure test and voice
transcription. The AI provides the reasoning and the language; Python provides structure, memory and guard-rails.

## 8. How the virtual courtroom works

1. The Court Master calls the matter and the Judicial Member invites opening submissions (no AI call needed).
2. You submit an argument. Python checks it against the fact rules and searches the record for relevant pages.
3. Python chooses the most appropriate next speaker (for example the Accountant Member when a contradiction is found,
   the DR at the Revenue stage) and sends one request containing: the approved brief, relevant page extracts, the
   transcript, pending questions, the contradictions log, the stage and the temperament.
4. The reply is validated, page references are checked against the actual documents, unknown authorities are flagged,
   and the statement is shown, spoken aloud and added to the transcript.
5. When you conclude, the Bench may ask one final clarification or reserve the matter for orders.

## 9. Document analysis methodology

* PDFs are read with PyMuPDF page by page; each page keeps its file name, category and PDF page number.
* Pages with almost no text are reported as probably scanned; the user can paste the text instead (OCR is not required).
* DOCX and TXT files are split into numbered parts so they can be cited the same way.
* If the record exceeds about 160,000 characters, large documents are summarised section-wise (source tags preserved)
  and the user is told exactly which pages were summarised or not processed.
* During the hearing, ordinary keyword search (no vector database) selects the most relevant pages for each turn.

## 10. AI role management

| Role | Personality and focus |
|---|---|
| Judicial Member | Formal, impartial, legally rigorous: interpretation, jurisdiction, procedure, natural justice, admissibility (Rule 29), burden of proof |
| Accountant Member | Numerically precise: bank statements, ledgers, dates, reconciliation, source and movement of funds |
| Departmental Representative | Assertive but fair: defends the lower authorities, challenges unsupported assertions, concedes where the record requires |

The bench temperament changes the depth and style of questioning only; it never predetermines the outcome.

## 11. Installation (Windows)

1. Install **Python 3.11 or 3.12** from python.org (tick *Add python.exe to PATH*).
2. Extract the ZIP file.
3. Double-click **`setup.bat`** (creates `.venv`, installs packages, generates the demo PDFs).
4. Double-click **`run.bat`** – the app opens at `http://localhost:8501` (bound to this computer only).

Manual alternative (any OS):

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python demo_case.py
streamlit run app.py
```

## 12. API configuration

1. Create a free API key in Google AI Studio.
2. In NyayaSim open **Settings**, paste the key (password field), keep or change the model name, and click
   **Test Connection** (it also lists the models available to your key).
3. Optional: copy `.env.example` to `.env` and put the key there to load it automatically. `.env` is excluded from Git.

The default model is `gemini-3.5-flash-lite` (checked against Google's model list in December 2026). Change it in
Settings at any time — no code change is needed.

## 13. Usage

Home → **Load Demonstration Case** → Case Preparation → tick the processing notice → **ANALYSE CASE** → review /
edit the brief → **PROCEED TO VIRTUAL COURTROOM** → choose temperament and length → **CALL THE MATTER** → argue →
**Conclude Arguments** → **PRONOUNCE SIMULATED ORDER** → Judgment & Evaluation → download Word files.

## 14. Demonstration case

A fully **fictional** Section 68 appeal for AY 2022-23: an interest-free loan of Rs. 25,00,000 from the assessee's
maternal uncle in Dubai, received in **two** NEFT credits (Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on
18.08.2021). The first tranche is traceable to a salary remittance; the second came from the lender's wife and is
supported only by an affidavit — a genuine evidentiary gap. Ten searchable PDFs (assessment order, CIT(A) order,
grounds, statement of facts, bank statement, ledger, confirmation, written submissions, Rule 29 application and a
12-page indexed paper book) are generated by `demo_case.py`. Every page is marked as fictional training material, and
no real judicial authority is cited.

## 15. Privacy considerations

* Nothing is sent to the AI on upload. Material is sent only when you start an AI action **and** tick the notice.
* Use fictional or anonymised documents. The API key stays in session memory (or your local `.env`).
* Saved hearing files never contain the API key; uploaded files, saved hearings and `.env` are git-ignored.
* The app binds to `localhost`, and Streamlit usage statistics are disabled.

## 16. Legal limitations

* AI output can be wrong. The models are instructed never to invent precedents, citations, evidence or page numbers;
  Python removes references to pages that do not exist and flags authorities not found in the uploaded material, but
  every output must be professionally verified.
* The application relies on the uploaded record; it has no legal database or live legal research.
* The Income-tax Act, 1961 and the Income-tax Act, 2025 are treated as different statutes; section numbers are not
  assumed to correspond.
* The simulated order and score are illustrative training aids only.

## 17. Screenshots (offline demonstration mode)

| Courtroom | Contradiction caught |
|---|---|
| ![Courtroom](docs/screenshots/02_courtroom.png) | ![Contradiction](docs/screenshots/03_contradiction_caught.png) |
| ![Evidence](docs/screenshots/04_present_evidence.png) | ![Scorecard](docs/screenshots/07_scorecard.png) |

## 18. Project structure

```
NyayaSim/
├── app.py                 Streamlit screens and buttons
├── ui_components.py       SVG artwork, courtroom HTML, voice player, charts
├── ai_engine.py           Gemini client, prompts, JSON validation, scoring rules
├── hearing_engine.py      Hearing state, turn-taking, fact checks, guards, save/resume
├── document_processor.py  PDF/DOCX/TXT extraction with page references, search
├── report_generator.py    Word order and reports (python-docx)
├── demo_case.py           Fictional demo case, demo PDFs, offline mode
├── styles.css             Premium courtroom theme
├── tests/test_core.py     Automated tests (pytest)
├── demo_documents/        Generated fictional PDFs
├── assets/                Original SVG artwork
├── .streamlit/config.toml Theme, localhost binding, no usage stats
├── setup.bat · run.bat    One-click Windows setup and launch
├── docs/                  Code guide (CODE_GUIDE.md) and screenshots
├── submission/            Capstone report (.docx) and presentation (.pptx)
└── requirements.txt · .env.example · .gitignore · PROJECT_STATUS.md · TEST_REPORT.md
```

## 19. Testing

`python -m pytest -q tests` runs 33 automated tests (extraction and page references, contradiction detection with
correct and incorrect statements, guards, rollback on AI failure, turn cap, score normalisation, Word files, save and
restore without the API key, duplicate prevention, hearing memory, error messages). See `TEST_REPORT.md` and
`PROJECT_STATUS.md` for exactly what was and was not tested.

## 20. Future scope

Optional OCR for scanned paper books, a curated library of user-supplied judgments with paragraph-level citation,
multi-ground hearings across several appeals, more fact-rule templates for common additions (sections 69A, 40A(3),
14A), a mentor mode with model answers, and export of the brief as a ready-to-file written submission.

## 21. Acknowledgement of AI-assisted development

This application was developed with the assistance of an AI coding assistant (Claude, by Anthropic), which generated
code and documentation from detailed requirements written by the developer. The developer defined the problem,
domain rules and demonstration case, reviewed the output and is responsible for the submission. The running
application uses Google Gemini for its AI features.

## Further documentation

- [docs/CODE_GUIDE.md](docs/CODE_GUIDE.md) – beginner-friendly explanation of each file, API integration, document extraction, session memory and AI role management
- [PROJECT_STATUS.md](PROJECT_STATUS.md) – completed features and honest testing status
- [TEST_REPORT.md](TEST_REPORT.md) – quality-assurance review and test results

---
<p align="center">© CA Manjunath M. Hegde · Academic project · Not an official platform</p>
