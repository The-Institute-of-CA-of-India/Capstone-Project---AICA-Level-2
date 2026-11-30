# Capstone Submission Readiness Checklist

## Application

- [x] Five-stage workflow (Upload → Validate → Analyse → AI Review → Export), with a visual progress tracker
- [x] Excel and CSV upload with flexible column mapping
- [x] Built-in synthetic demo data (one click)
- [x] 10 deterministic exception checks with configurable thresholds
- [x] Each finding has an ID, a transaction reference, a category, an amount, a risk, a reason and a procedure
- [x] De-duplicated (unique) financial exposure
- [x] Gemini integration (`google-genai` SDK) with structured anti-hallucination prompts
- [x] v1.0.1: OpenAI as an alternative provider; sidebar dropdown (Gemini / OpenAI / Offline Mode); limited automatic retries
- [x] Clearly labelled offline mode
- [x] Masking, payload preview, explicit consent, narrations excluded by default
- [x] Human-in-the-loop status (Pending / Accepted / Rejected / Resolved) and remarks
- [x] KPI cards, category and risk charts, searchable and filterable register
- [x] 5-sheet Excel workbook and branded PDF, with deterministic and AI content distinguished
- [x] No hard-coded keys; no data retained after the session
- [x] `run.bat` Windows launcher

## Quality

- [x] 64 automated tests, all passing (`sample_outputs/test_results.txt`)
- [x] The demo dataset reproduces all 57 planted exceptions exactly
- [x] Sample Excel and PDF reports in `sample_outputs/`
- [x] UI screenshots in `sample_outputs/screenshots/`

## Documentation

- [x] README.md, LICENSE, .gitignore, .env.example
- [x] Project_Summary.md, Problem_Statement.md, Technical_Architecture.md
- [x] AI_Tools_and_Prompts.md, Responsible_AI_Framework.md
- [x] Testing_and_Validation.md, User_Manual.md
- [x] Capstone_Video_Script.md, Submission_Checklist.md

## To do before submission (by the candidate)

- [ ] Run `run.bat` on your own Windows 11 machine and confirm that the app opens
- [ ] Add your OpenAI (and/or Gemini) API key to `.env`, select the provider in the sidebar and perform one live AI run (see Testing_and_Validation §3)
- [ ] Optionally regenerate the sample reports after a live AI run and save them as `Sample_Report_AI_Mode.*`
- [ ] Record the 5-minute video using `Capstone_Video_Script.md`
- [ ] Optionally complete the benchmarking table in Project_Summary §6.1 with measured results
- [ ] Add your name and ICAI membership or registration number where the course requires them
- [ ] Confirm that `.env` is **not** included in the upload (`git status` should not list it)
- [ ] Upload to GitHub (instructions in the README / final notes) and submit the repository link and video
