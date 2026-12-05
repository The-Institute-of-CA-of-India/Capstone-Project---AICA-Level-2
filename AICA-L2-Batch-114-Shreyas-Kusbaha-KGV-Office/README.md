# KGV Office | ICAI AICA Level 2 Capstone

**AI-assisted Chartered Accountancy practice management and compliance automation system**

## Project overview
KGV Office addresses everyday office coordination problems in a Chartered Accountancy practice: task ownership, information dependencies, attendance, leave, statutory deadlines, and director-level accountability. The project was developed through AI-assisted software development in Google AI Studio. The application itself does not require a Gemini, Claude or OpenAI API key.

This repository contains an academic edition of the exported application. It uses fictional accounts and local Firebase emulators only. The operational office deployment, live identifiers and credentials are not included. The cloud integration design is documented for assessment, not enabled in this edition.

## Features

- Director and employee workspaces, client and employee registers, task assignment and tracking.
- Information requests, blocker tracking, verification, rework and director-approved task transfers.
- Attendance, rotating personal QR links, punctuality, leave and attendance correction workflows.
- Client-wise compliance obligations, due dates, imports, reminders, filing acknowledgements and approvals.
- In-app notifications, dashboards, reporting and Excel report export.
- Google Sheets, email/calendar reminders and encrypted backup integration design (reference only).

## Technology and architecture

| Layer | Technology |
| --- | --- |
| Development assistance | Google AI Studio |
| Frontend | React, TypeScript, Vite, Poppins |
| Backend | Node.js HTTP server |
| Data and authentication | Firebase Auth and Firestore (local emulators) |
| Attendance | Signed QR tokens, server validation |
| Optional production integrations | Google Apps Script, Sheets, Calendar, email and encrypted Drive backups (disabled in this edition) |

```mermaid
flowchart TD
  D[Director browser] --> UI[React workspace]
  E[Employee browser] --> UI
  UI --> API[Authenticated Node.js API]
  UI --> AUTH[Local Firebase Auth emulator]
  API --> AUTH
  API --> DB[Local Firestore emulator]
  API --> R[Reports and QR validation]
  API -. Production design only .-> G[Google automation bridge]
```

The academic runtime refuses cloud mode and binds to localhost. Direct browser access to Firestore is denied by the supplied rules; application data operations are routed through the backend. Local demo behavior does not establish the effectiveness of live office network restrictions or production IAM.

## Run locally (macOS)

Prerequisites: Node.js 24, npm, Firebase CLI and a compatible Java runtime for Firestore emulation. Install dependencies and emulator binaries from their official sources; internet may be needed for initial setup. No cloud AI API key or Firebase service-account credential is needed.

From this project folder, run:

```sh
npm ci
npm run local
```

Open **http://127.0.0.1:5173** after the local server starts. The command runs local checks, seeds fictional accounts and starts the emulator-based application. If required ports are occupied, stop the conflicting local test process rather than changing the live office deployment. Stop the demo with Ctrl+C. Do not enter real client or employee records.

| Role | Synthetic login | Demo password |
| --- | --- | --- |
| Director | director@kgv.test | DemoDirector123! |
| Employee | employee@kgv.test | DemoEmployee123! |
| Second director | director2@kgv.test | DemoDirector234! |
| Second employee | employee2@kgv.test | DemoEmployee234! |

These credentials are created only inside local Firebase emulators. They are not production accounts. The emulator data is not intended as permanent office storage.

`npm start` deliberately starts a locked, non-data-access mode; use `npm run local` for the working academic demonstration.

## Suggested demonstration

1. Sign in as the director and create a fictional client and task.
2. Assign the task to the synthetic employee and switch to the employee account.
3. Demonstrate progress tracking, an information request and the director's acknowledgement or approval.
4. Demonstrate attendance, leave, QR and compliance features with fictional records. Startup tests may already create check-in and check-out records for the first employee; use the second synthetic employee for a fresh QR demonstration if needed.
5. Review the dashboard and reports. Explain optional production integrations using the reference files rather than connecting a live account.

## AI-assisted development methodology
The project applies AI-assisted development to requirements translation, iterative implementation, workflow checks and debugging. Financial, compliance, role and attendance rules are implemented as conventional application logic rather than sending office information to an AI model during ordinary use.

## Source layout
- `src/` — React frontend and user workflows.
- `server/` and `server.js` — backend, authorization, attendance, compliance and reporting.
- `scripts/` — local setup, seed and tests.
- `docs/integration-reference/` — disabled/reference-only integration source and historical production design.
- `firebase.json` and `firestore.rules` — local emulator configuration and direct-access restrictions.

## Verification status
Six offline test suites passed in the academic packaging environment: runtime policy, locked mode, encrypted backup, punctuality, reporting, and QR links. Subsequently, on 5 December 2026, the participant ran `npm ci` and `npm run local` on macOS (Node 24.23.0, npm 11.21.3, Firebase CLI 15.38.1, Java 21.0.13.1). The supplied terminal output showed zero npm-reported vulnerabilities across 219 audited packages, successful TypeScript/Vite compilation, successful local emulator startup, and all 19 migration boundary checks passed. The participant reported that the application workflows worked and confirmed QR generation using the second synthetic employee. Live integration delivery, phone-based QR scanning and production acceptance are not established by these tests. See `docs/VERIFICATION.md`.

## Rights and permitted use
See `RIGHTS-NOTICE.txt`. The submission is subject to ICAI's official capstone declaration, including its ownership, publication and usage provisions. Third-party dependencies retain their respective licenses. The academic edition is intended for local demonstration, not approved for production deployment.
