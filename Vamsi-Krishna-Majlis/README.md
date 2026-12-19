# Majlis
## AI-powered bilingual meeting assistant for finance and business professionals

**AICA Level 2 Capstone Project | Vamsi Krishna, Chartered Accountant**

### Business problem
Finance and accounting professionals in Gulf countries may attend meetings conducted in Arabic, English or both. Language barriers can make it difficult to follow discussions, confirm amounts and deadlines, and prepare reliable minutes. Majlis assists with those tasks while preserving human review.

### What Majlis does
- Displays streaming English captions from authorised Arabic speech, with Kuwaiti/Gulf dialect profiles.
- Supports bilingual and interpreter workflows and a dedicated streaming-translation preview.
- Provides microphone selection, noise calibration and voice-detection controls.
- Offers Live-only mode and an opt-in temporary Meeting Notes mode.
- Produces a free local extractive outline or an optional paid AI draft of summaries, minutes and action items. The user reviews and corrects draft minutes before export.
- Exports transcript text, Word-compatible RTF, or PDF via browser Print / Save as PDF.
- Provides password protection, responsive desktop/mobile layout, and a free scripted demo.

### Run locally (reviewer quick start)
Requires Node.js 24+ and a current browser.

1. Open a terminal in this directory and run `npm ci --ignore-scripts`.
2. Copy `.env.example` to `.env`. Never commit or share the resulting file.
3. Run `npm run password` and choose your own strong password. Copy the printed password hash into APP_PASSWORD_HASH in .env.
4. Generate a signing secret with `node -e "console.log(require('node:crypto').randomBytes(32).toString('hex'))"` and place it in SESSION_SECRET.
5. Run `npm start`. Open http://localhost:3000 and sign in.
6. Select **Demo · Free**, choose Meeting Notes for the full scripted transcript, and press Start. Stop before generating a summary or minutes. The demo uses scripted text, not speech recognition.

Windows reviewers can alternatively run Setup-Majlis.cmd and Launch-Majlis.cmd with Node 24+ available. See docs/WINDOWS-FIRST-USE.md.

### Live translation
Use your own OpenAI API key, stored only in .env or server environment. Live use may incur charges; no credentials are supplied. Select Live microphone, confirm consent, start and allow microphone access. For real meetings, obtain authorisation for external processing and any retention. Live operation needs provider access and a compatible network; remote provider retention policies apply. Do not use confidential sample data.

### Architecture
Browser (HTML/CSS/JavaScript) captures authorised microphone audio and displays captions. Node.js handles authentication, configuration, provider sessions and text requests. OpenAI processes live audio or authorised text via WebRTC and text APIs. Meeting notes remain temporarily in browser memory; export is explicit. No application database or automatic audio recording is included.

### Tests
Run `npm run check`, `npm test`, and `npm run test:browser` with supported Chromium installed. A fresh source replay on 18 December 2026 passed syntax checks and 80 unit/HTTP tests. The browser runner could not start the installed Chromium wrapper in this environment; historical development records show 41 passing simulated Chromium scenarios. No actual API calls were made for these tests. See evidence/VALIDATION.md.

### Limits and responsible use
Kuwaiti/Gulf dialect and finance terminology accuracy, physical microphone range, latency, cost and sustained provider operation have not been independently established. Verify all numbers, currencies, names, negations and decisions against authorised records. Do not treat draft minutes or translations as authoritative. No offline speech recognition is included. Scripted demo and local outline are free of provider calls; optional live and AI drafting are billable. Exported copies are outside the application's control.

### Review package
- Project report and user guide: docs/Majlis_Project_Report.pdf
- Presentation: docs/Majlis_Capstone_Presentation.pptx
- Narration and recording instructions: docs/Majlis_Video_Script.pdf
- Technical reference: docs/PRIVACY-AND-VALIDATION.md and docs/DEDICATED-WEBRTC.md
- Tests: test/ and scripts/browser-smoke.js
- Validation evidence: evidence/VALIDATION.md

This is a clean source snapshot of the streaming-interpretation-upgrade branch at commit d07709c7de671f77a7cc669fe3ef5f5a1dcd6278. Runtime and test source files are unchanged. Some internal documentation was omitted or adjusted for submission. Historical engineering guides describe development-time status; they are not evidence of current deployment.
