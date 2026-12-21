# NyayaSim – Code Guide for Beginners

Developed by CA Manjunath M. Hegde


## The seven Python files

| File | Purpose in one line | Important functions |
|---|---|---|
| `app.py` | The screens and buttons (Streamlit). | `init_state()`, `sidebar()`, `page_home()`, `page_case_prep()`, `page_courtroom()`, `argument_dock()`, `run_action()`, `evidence_panel()`, `pronounce()`, `page_judgment()`, `page_settings()`, `ai_access()`, `autosave()` |
| `document_processor.py` | Reads PDF, DOCX and TXT files into tagged pages and searches them. | `extract_file()`, `extract_pdf()`, `format_pages()`, `search_pages()`, `render_pdf_page()` |
| `ai_engine.py` | Talks to Gemini; holds the prompts, role personalities and JSON checks. | `GeminiClient.generate()`, `generate_json()`, `test_connection()`, `transcribe()`, `analyse_case()`, `hearing_turn()`, `generate_order()`, `generate_scorecard()`, `normalise_scorecard()`, `pressure_test()`, `parse_json()` |
| `hearing_engine.py` | The court master: state, turns, fact checks, guards, save and resume. | `new_hearing()`, `open_hearing()`, `process_action()`, `plan_next()`, `check_submission()`, `build_turn_prompt()`, `apply_reply()`, `conclude()`, `validate_references()`, `unsupported_citations()`, `export_session()`, `validate_import()` |
| `report_generator.py` | Creates the Word files. | `order_docx()`, `scorecard_docx()`, `pressure_docx()`, `transcript_docx()`, `new_document()` |
| `demo_case.py` | Fictional demonstration case, its PDFs, its fact rules and the offline mode. | `generate_demo_documents()`, `DEMO_FACT_RULES`, `offline_turn()`, `offline_order()`, `offline_scorecard()` |
| `ui_components.py` | Visual parts: SVG artwork, courtroom HTML, voice player and charts. | `bench()`, `parties()`, `speech_panel()`, `transcript_html()`, `tts_player()`, `radar_chart()`, `score_ring()` |

## API integration

`GeminiClient` in `ai_engine.py` creates `genai.Client(api_key=...)` from the official `google-genai` SDK and calls
`client.models.generate_content(model=..., contents=..., config=GenerateContentConfig(...))`. The config sets the
system instruction, the temperature and `response_mime_type="application/json"`, so that the reply is JSON. Every call
increases a counter that is checked against the session limit. Errors are converted into plain-English messages. The
model name comes from Settings (default `gemini-3.5-flash-lite`), so it can be changed without editing code.

## Document extraction

`extract_pdf()` opens the PDF from memory with PyMuPDF and loops over the pages. For each page it stores
`{"doc", "category", "page", "text"}`. A page with fewer than 25 characters is reported as probably scanned. Word and
text files are split into numbered parts of about 3,000 characters. `format_pages()` places the tag
`[DOCUMENT: name | PDF PAGE: n]` before each page when the text is sent to the AI.

## Session memory

Streamlit runs `app.py` again from top to bottom on every click. Values that must survive this, such as the
case, pages, brief, hearing, order and scorecard, are stored in `st.session_state`. The hearing is a plain
dictionary created by `new_hearing()`, so it can also be saved to JSON and restored. Widget values that need to
survive a change of screen (for example a half-written argument) are copied back into session state at the start of
each run.

## AI role management

The three personalities are text profiles in `ROLE_PROFILES`, combined with the chosen bench temperament in
`courtroom_system_prompt()`. For each submission, `plan_next()` in Python chooses the suggested speaker and stage. For
example, a contradiction goes to the Accountant Member, presented evidence goes to the Accountant Member, and the
Revenue stage goes to the DR. `build_turn_prompt()` assembles the brief, relevant pages, transcript, pending questions
and fact-check results. `apply_reply()` validates the answer and enforces the speaker where it matters.

## Technologies and Python concepts actually used

**Technologies**

| Technology | Used for |
|---|---|
| Python 3.11+ | All application logic |
| Streamlit | Web interface, session state, file upload, audio recording, charts display |
| Custom CSS and original SVG | Premium courtroom styling, illustrations, nameplates |
| Google Gemini API (`google-genai` SDK) | Case brief, courtroom turns, order, scorecard, pressure test, voice transcription |
| PyMuPDF | PDF text extraction and page images |
| python-docx | DOCX reading and Word report generation |
| ReportLab | Generation of the fictional demonstration PDFs |
| Plotly | Radar chart and bar chart |
| pandas | Tables shown in the interface (installed with Streamlit) |
| python-dotenv | Optional `.env` key loading |
| Browser Web Speech API | Spoken responses |
| JSON | AI responses, save and resume |
| pytest; Streamlit AppTest | Automated testing |

**Python concepts**

Modules and imports · functions with default arguments · classes (`GeminiClient`) and a custom exception (`AIError`) ·
`try/except/finally` error handling · dictionaries and lists as data structures · list and dictionary comprehensions ·
regular expressions (`re`) · f-strings · type hints with `from __future__ import annotations` · `lambda` (sort keys and
`re.sub` callbacks) · nested functions and `nonlocal` · JSON serialisation · in-memory files (`io.BytesIO`) · file
handling with `os` · `datetime` and `uuid` · `html.escape` for safe output · pytest fixtures and parametrised tests.

## Note on AI-assisted development

This application was developed with the help of an AI coding assistant (Claude, by Anthropic). I prepared detailed
requirements covering the problem, the courtroom workflow, the legal-accuracy rules and the demonstration case. The
assistant generated the code, tests and documentation. I reviewed, ran and tested the application. The running
application uses Google Gemini for its AI features. I do not claim the code was written entirely by hand.
