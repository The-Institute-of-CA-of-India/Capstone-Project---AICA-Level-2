# NyayaSim – Project Status

Version 1.2 · December 2026 (after QA review – see TEST_REPORT.md) · Developed by CA Manjunath M. Hegde

## Completed functionality

| Priority | Feature | Status |
|---|---|---|
| 1 | Streamlit app with premium courtroom theme, six screens, collapsible sidebar | Done |
| 1 | Fictional Section 68 demonstration case (10 searchable PDFs, 28 pages) | Done |
| 1 | PDF / DOCX / TXT upload with categories and page references; manual paste | Done |
| 1 | AI case brief (16 points) with editable additions and grounds tables | Done |
| 1 | Text-based hearing with Judicial Member, Accountant Member and DR | Done |
| 1 | Transcript, simulated order, advocacy scorecard, Word downloads | Done |
| 2 | Voice input (record → Gemini transcription → edit → submit) | Done |
| 2 | Spoken responses (browser speech; Play / Stop / rate; distinct voice settings) | Done |
| 2 | Present Evidence with page image, extracted text and search | Done |
| 2 | Catch My Contradiction (deterministic rules + AI) with correction tracking | Done |
| 2 | Save and resume (JSON, validated, no API key) | Done |
| 3 | Pressure Test My Case with severity classification and Word report | Done |
| 3 | Offline demonstration fallback (clearly labelled, demo case only) | Done |
| QA | Autosave and recovery, duplicate-submission guard, confirmation before discarding a hearing, page/figure checks on AI text, courtroom visual upgrade | Done (v1.1) |

## Testing status (honest)

### Tested in the development environment (Linux, Python 3.13, Streamlit 1.68, google-genai 3.12)

33 automated tests pass. Full details per review question are in `TEST_REPORT.md`.

| # | Check | How | Result |
|---|---|---|---|
| 1 | Syntax and imports | `py_compile`, import of every module | Pass |
| 2 | Application start-up | `streamlit run` + health check + headless Chrome | Pass |
| 3 | Load demonstration case | Browser click and Streamlit AppTest | Pass – 10 files, 28 pages |
| 4–5 | PDF extraction and page references | pytest | Pass |
| 8–9, 13–14 | Start hearing, submit arguments, history, conclude | AppTest (offline mode and a simulated Gemini client) + browser | Pass |
| 10 | Detection of the single-remittance contradiction | pytest (4 phrasings) + browser | Pass – cites 05_Bank_Statement.pdf p.1 |
| 11 | Acceptance of the correct two-remittance statement and correction tracking | pytest + browser | Pass |
| 12 | Present documentary evidence | AppTest + browser | Pass |
| 15–17 | Simulated order, advocacy score maths, Word downloads open | pytest + AppTest | Pass |
| 18, 21 | Save / restore; API key absent from export (even if pasted into an argument) | pytest | Pass |
| 19 | Invalid API key handling | Real call to Google's API with an invalid key | Pass – plain-English message |
| 22 | Protection against unsupported citations and invented page numbers | pytest | Pass |
| – | Malformed JSON, AI failure rollback, turn cap | pytest | Pass |

### NOT tested (please verify on your laptop)

| Feature | Why not tested here |
|---|---|
| Live Gemini responses (case brief, hearing turns, order, scorecard, pressure test, transcription) with a **real API key** | No API key was available. The live code path was exercised with a simulated client that returns Gemini-style JSON, and the real API was contacted only with an invalid key. |
| Quality of the AI's legal reasoning and whether it follows every instruction | Requires live runs; the Python guards reduce but cannot eliminate AI error. |
| `setup.bat` and `run.bat` | Written for Windows; no Windows machine was available. |
| Microphone recording and browser speech output | Need a real browser with a microphone and speakers. |
| Default model name `gemini-3.5-flash-lite` | Taken from Google's published model list; use **Test Connection** to confirm it is available for your key and switch if necessary. |
| Large real-world paper books (hundreds of pages) and scanned PDFs | Summarisation path is implemented but only unit-level tested. |

## Known issues / limitations

* Browsers may block automatic speech until you interact with the page; press **▶ Play statement** if needed.
* Deterministic fact rules exist only for the demonstration case. For your own cases the AI performs the comparison,
  and Python flags amounts you mention that do not appear anywhere in the documents.
* Page images in Present Evidence require the original PDF in the current session (text is always available).
* Offline mode uses pre-written responses and heuristic scoring; it is a fallback, not a substitute for the AI.

## Next steps

1. Run `setup.bat`, then `run.bat`, enter the API key and click **Test Connection**.
2. Run the demonstration flow once with the live API.
3. Report any error message text so it can be fixed quickly.
