# Capstone Showcase Video Script (about 5 minutes)

**Setup before recording:**

- Run `run.bat` and maximise the browser at 100% zoom.
- Clear the session.
- Close other tabs and turn on Do Not Disturb.
- Have the Excel and PDF viewers ready.
- If you are using AI, confirm that `.env` has a working key and the right provider is selected in the sidebar.

| Time | Section | On screen | Narration (suggested) |
|---|---|---|---|
| 0:00–0:35 | **Introduction and business problem** | App header (empty state) | "Hello, I am [Name] of Arora Nakul & Associates. This is ANA SmartLedger, my ICAI AICA Level 2 capstone. In our practice, ledger scrutiny is repetitive: filters and formulas rebuilt for every client, inconsistent coverage between staff, exposure counted twice, and queries typed by hand. My goal was to automate the mechanical part and keep professional judgement firmly with the reviewer." |
| 0:35–1:20 | **Technical architecture** | Show `documentation/Technical_Architecture.md` diagram, or narrate over the stepper | "The solution is a five-stage workflow: Upload, Validate, Analyse, AI Review and Export. It is built in Python with Streamlit, Pandas, Plotly, OpenPyXL and ReportLab. The key design choice is that detection and every number are deterministic Python. An AI model (Google Gemini or OpenAI, selectable in the sidebar) is used only to interpret a masked summary of the findings. It is an AI-assisted sequential workflow with a human in the loop, not an autonomous agent. It runs on an ordinary Windows laptop with no database or cloud hosting." |
| 1:20–2:00 | **Live demo: upload and validate** | Click **Load demonstration data**; show the mapping; open ② Validate | "I'll load the built-in synthetic ledger: about 500 transactions for a fictional textile trader, with no real names, PAN or GSTIN. The app auto-maps columns, so a different export format just needs a dropdown change. Validation confirms 504 rows, no exclusions, and the date range." |
| 2:00–3:00 | **Live demo: analyse and review** | ③ Analyse: KPIs, charts, register; filter Risk = High; set two statuses with remarks; show the progress bar; briefly change materiality in the sidebar | "Ten configurable rules run instantly. These include duplicates, missing narrations and vouchers, unusually large amounts relative to each ledger, round sums, weekend postings, personal-expense keywords, negative or two-sided entries, and out-of-period dates. We have 57 indicators on 49 transactions. Notice unique exposure of about 21.9 lakh against 33.6 lakh gross: a transaction with three flags is counted once. Each finding has an ID, a reason and a verification procedure. I'll accept this duplicate for verification and reject this weekend entry with a remark. Thresholds are adjustable, and my review work is preserved." |
| 3:00–3:55 | **AI integration and responsible AI** | ④ AI Review: privacy panel; expand the JSON; tick consent; Generate; show the badge, the guard line and the client queries | "Before anything leaves the machine, I see exactly what will be sent. Party names become tokens, identifiers are scrubbed, and narrations are excluded unless I authorise them. Only after I consent does the selected model (here, OpenAI) draft the summary, observations, implications, procedures and client queries. The prompt forbids calculations, invented values and statutory citations, and a hallucination guard checks the response. Tokens are re-identified locally. Without a key, the app offers an offline mode that is clearly labelled as not AI-generated. I then sign off that I have reviewed this draft." |
| 3:55–4:35 | **Reports** | ⑤ Export: Prepare and download; open the PDF (pages 1, 4 and 6) and the Excel sheets | "The export produces a five-sheet Excel working paper and a branded PDF. The report separates deterministic findings, marked D, from AI-assisted interpretation, marked AI. It also includes the review status, the methodology, the limitations and a professional judgement disclaimer." |
| 4:35–5:00 | **Practical utility and close** | Return to the dashboard | "For a practice, this means full-population testing, consistent documented thresholds and faster working papers, while the CA stays in control. Benefits should be measured with the benchmarking procedure in my documentation; I do not claim untested time savings. Thank you. ANA SmartLedger, by Arora Nakul & Associates, aroranakul.com." |

**Recording tips:**

- Use 1080p.
- Keep the mouse movements slow.
- Pre-run the AI call once so that you know its timing.
- If the API is unavailable during recording, show offline mode and say so explicitly. Never present offline output as
  AI output.
