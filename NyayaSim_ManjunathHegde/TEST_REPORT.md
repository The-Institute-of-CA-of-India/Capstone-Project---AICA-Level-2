# NyayaSim – Quality Assurance and Test Report (v1.1)

Reviewer role: independent Python developer, QA engineer, UI/UX designer and practising CA
Date: 19 December 2026 · Build tested: v1.1

## How the testing was done

| Method | What it covers |
|---|---|
| **33 automated tests** (`python -m pytest -q tests`) | Document extraction, page references, contradiction rules, guards, hearing logic, scoring, Word files, save/resume, error messages |
| **Streamlit AppTest scripts** (headless) | Clicking every button through the full hearing in offline mode, and in live mode with a **simulated Gemini client** that returns Gemini-style JSON (including fenced and malformed JSON) |
| **Real browser walkthrough** (Google Chrome, headless, 1600×1000) | Demo load → brief → courtroom → wrong statement → correction → present evidence → DR → rejoinder → conclude → order → scorecard; JSON upload to resume; browser console checked for JavaScript errors (none) |
| **LibreOffice** | Each Word file (.docx) opened and converted to PDF to confirm it opens and carries the disclaimer header and page numbers |
| **Real Google API call** | With a deliberately invalid key, to confirm the error message |

Environment: Linux, Python 3.13, Streamlit 1.68, google-genai 3.12, PyMuPDF 2.3. **No real Gemini API key and no
Windows machine were available.**

## Results against the 15 review questions

| # | Question | Result | Evidence / notes |
|---|---|---|---|
| 1 | Does every button work? | **Pass** (with fixes) | All Home, Case Preparation, Courtroom, Judgment, Settings and sidebar buttons exercised. Fixed: Request Rejoinder after the DR had argued routed the reply back to the DR; "Start new case" and "Load Demonstration Case" discarded a hearing without asking. |
| 2 | Do Streamlit reruns lose hearing progress? | **Pass** (with fixes) | Hearing state lives in session state and survives every rerun. Fixed: an unfinished argument was lost when visiting another screen (now kept); a browser refresh lost everything (now autosaved to `saved_hearings/` on your computer, with a "Recover autosaved session" button on Home; can be switched off). |
| 3 | Do AI participants remember previous arguments? | **Pass (prompt level)** | Each turn sends the brief, the last 30 transcript entries in full (older ones abridged), pending questions and the contradictions log; a test confirms the first submission is still in the prompt three turns later. Whether Gemini *uses* the memory well needs a live run. |
| 4 | Do the Judicial and Accountant Members behave differently? | **Pass (design) / live check pending** | Separate role instructions (law and procedure vs numbers and documents); Python routes evidence and contradiction turns to the Accountant Member. Actual tone needs a live run. |
| 5 | Does the DR challenge weak arguments? | **Pass (design)** | Fixed: the AI could skip the DR's turn; Python now guarantees the DR speaks at the Revenue stage and stops the DR interrupting Bench questioning. DR instructions require challenge **and** fair concessions. |
| 6 | Is the single-remittance claim detected? | **Pass** | Deterministic check fires on 4 phrasings ("single banking transaction", "one remittance", "lump sum", "Rs. 25,00,000 on 10th August"); the Accountant Member responds citing **05_Bank_Statement.pdf p.1** and **10_Paper_Book.pdf p.3**. Fixed: the quote was cut at "Rs." because of sentence splitting. |
| 7 | Is a correct two-remittance explanation accepted? | **Pass** | Correct statements and "not in a single transaction" are not flagged; a later correction is marked "Corrected", acknowledged, and shown in the scorecard with both quotes. |
| 8 | Are evidence page references accurate? | **Pass** (with fixes) | References are checked against the actual pages; invented pages are removed. Added: page numbers mentioned in the AI's own words (e.g. "page 14 of the paper book") are now checked too, and the evidence ranking prefers the bank statement over the statement of facts. |
| 9 | Does the AI invent case law or facts? | **Guarded; live check pending** | Instructions forbid it; Python flags any authority not found in the uploaded material and (new) any figure not found in the record. Guards reduce, but cannot fully eliminate, AI error. |
| 10 | Are there duplicate transcript messages? | **Pass** (with fix) | Fixed: clicking Submit again while the Bench was responding could record the same argument twice; identical consecutive submissions are now refused. |
| 11 | Do voice recognition and playback work? | **Partly verified** | The player renders without errors and shows a manual Play button when the browser blocks automatic speech. Microphone recording and transcription need a real microphone and API key — **not tested**. |
| 12 | Are API failures handled? | **Pass** | Invalid key verified against Google's real API; 403/404/429/5xx/network messages unit-tested; on failure the argument is not lost and the transcript is rolled back. |
| 13 | Do Word reports download and open? | **Pass** | Order (3 pages), scorecard (3), pressure test (2) and transcript (2) open in LibreOffice with the disclaimer header and "Page X of Y". Fixed: an empty header row in the order's particulars table. Bookman Old Style is used on Windows (a substitute font appears on systems without it). |
| 14 | Do advocacy scores add up? | **Pass** | Python (not the AI) clips each score to its maximum, excludes non-applicable criteria and normalises to 100; tests cover clipping and normalisation; grade bands verified. |
| 15 | Is sensitive information in GitHub files? | **Pass** (with fix) | No API keys or personal email in the code. `.env`, saved hearings, autosaves, uploads and the private demo guide are git-ignored. Fixed: a test used a fake key starting with "AIza…" that GitHub's secret scanner could have blocked. |

## Visual improvements to the courtroom

* **Judicial bench:** walnut bench with grain, an arched gold backdrop, high-backed seats behind each member and a
  panelled desk front.
* **Nameplates:** engraved brass plates with bevel and screw heads.
* **Active speaker:** soft gold glow, animated "speaking" sound bars, and a green "Your turn to address the Bench"
  marker on your counsel table.
* **Screen focus:** after each response the page scrolls back to the bench, so the reply is always in view.
* **Document viewer:** framed header (document, category, page X of N), Previous/Next page buttons, the page image on
  a paper mount beside the exact extracted text the AI reads.
* **Microphone:** always-visible recorder with a clear external-processing note and Transcribe button.
* **Action buttons:** two rows of three full-width buttons, so labels are no longer cut off.
* **Transcript:** colour-coded court-record timeline with filters (Bench / DR / my submissions / fact-check flags).
* **Scorecard:** gold ring gauge, readable radar labels, criteria cards with progress bars and transcript quotes.
* **Order:** paper-style order in Bookman with a ground-wise table.

## Not tested — please verify on your laptop before recording

1. **Live Gemini responses** with your key (brief, hearing, order, scorecard, pressure test, transcription).
   Click Settings → Test Connection first; it also lists the models your key can use.
2. **setup.bat / run.bat** on Windows.
3. **Microphone and spoken output** in your browser (Chrome or Edge recommended).
4. **Large real paper books** (hundreds of pages) and scanned PDFs.

## Known limitations (unchanged by design)

* Deterministic fact rules exist only for the demonstration case; for your own cases the AI does the comparison and
  Python flags amounts that appear nowhere in the documents.
* Offline mode is a labelled fallback with pre-written responses, not AI.
* AI output must be professionally verified; the app is an educational simulation.
