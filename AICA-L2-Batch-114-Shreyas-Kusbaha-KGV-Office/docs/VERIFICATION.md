# Academic packaging and verification

## Changes relative to uploaded Google AI Studio export
- Replaced the hardcoded Firebase web configuration with a synthetic local-only configuration.
- Removed a hardcoded authentication account identifier and production Cloud Run service identifier.
- Forced the runtime to refuse cloud mode and Cloud Run deployment variables; loopback-only server binding.
- Changed standard build/dev commands to the local emulator workflow. `npm start` starts locked mode.
- Moved Google OAuth, Sheets, email, calendar and automation scripts into reference-only text files. No scheduled jobs are activated by the academic application.
- Replaced the migration README with an ICAI-oriented project overview, demo instructions and architecture.
- Added exclusions for credentials, local settings and build artifacts, and a rights notice.
- Kept existing local business workflows and dependency lockfiles, subject to build verification.

## Executed checks
- test-runtime.mjs: PASS — PASS: 10 deterministic runtime policy assertions (not proof of live proxy behaviour).
- test-locked.mjs: PASS — PASS: Locked mode denies protected APIs and source files; no database connections.
- test-backup.mjs: PASS — PASS: encrypted backup round-trip, tamper rejection, fresh encryption.
- test-punctuality.mjs: PASS — PASS: 40 offline punctuality, personal QR and network policy assertions.
- test-reports.mjs: PASS — PHASE 9 OFFLINE TESTS PASSED: time partitions, reassignment attribution, overlapping status intervals, deadline basis, current backlog, attendance, incomplete history, date validation, Excel text safety.
- test-qr-links.mjs: PASS — PASS: 33 QR link format, parsing, binding and expiry assertions.

- Cloud mode and Cloud Run environment startup: rejected.
- Emulator startup without local emulator hosts: rejected.
- Static archive inspection: no original Firebase API-key-shaped value, original production identifiers, nested Git directory or files over 100 MB in packaged submission.

## Not verified
The packaging environment used Node 22.16.0 for offline tests. `npm ci --offline` failed because a dependency was absent from the npm cache. Full npm installation, audit, TypeScript/Vite compilation, Firebase CLI emulator transactions, browser UI demonstration, and live production acceptance were not run. The source scan is not a comprehensive security audit. No live cloud resource was contacted or changed.

## Subsequent participant-local verification (5 December 2026)
Based on the participant's supplied Terminal output and manual testing feedback:
- macOS environment: Node 24.23.0, npm 11.21.3, Firebase CLI 15.38.1, Temurin Java 21.0.13.1.
- `npm ci`: 218 packages installed, 219 audited, zero vulnerabilities reported by npm at the time of testing.
- `npm run local`: TypeScript/Vite build succeeded (1,660 modules transformed); runtime policy, backup, locked mode and reporting tests passed.
- Local Firebase Authentication and Firestore emulators started using `demo-kgv-office`; synthetic accounts seeded.
- All 19 migration boundary checks passed; local server started on port 5173.
- Participant reported the application workflows were working and confirmed QR generation with the second employee after the first account had test attendance records.
- Warnings about package deprecation, installation scripts, bundle size and cloud metadata were non-blocking in this run. The Firestore permission-denied message occurred during an expected access-denial check.

These results are reported from the participant's environment, not independently rerun in the packaging environment. Phone-based QR scanning, live Google integration delivery and production deployment acceptance remain unverified. This is not a comprehensive security audit.
