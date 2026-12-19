# Validation and sanitization record
18 December 2026. Source commit d07709c7de671f77a7cc669fe3ef5f5a1dcd6278.

## Fresh execution
- Node v24.24.0: npm ci --ignore-scripts --offline completed.
- npm run check: passed.
- npm test: 80 passed, 0 failed, 0 skipped.
- npm run test:browser: blocked during startup because the environment's Chromium launcher could not find its executable. No browser scenario was passed in this run.
- Prior recorded validation (4 November 2026): 80 unit/HTTP and 41 simulated Chromium scenarios. See docs/TEST-RESULTS.md. This is historical and not new test evidence.
- The submitted runtime and test source files match the pinned GitHub snapshot. No real microphone, provider account, live call or production deployment was tested in this review.

## Sanitization
All 56 tracked file downloads were matched against Git blob sizes and SHA-1 identifiers. The review copy excludes Git history, .github workflow, real environment files, node_modules, logs and generated artifacts. The original internal README and owner-specific release audit are replaced by a submission-focused README and this record. Technical references have been retained, with the private repository name removed where present. No real environment or Render configuration was accessed. The .env.example contains blank credential fields. Recognizable key-pattern hits were reviewed and are synthetic test fixtures. A pattern review does not guarantee the absence of all possible sensitive information; the author should review the package before public upload.

## Before recording
Test the free scripted demo. Use only fictional meeting material. If presenting live mode, the author must approve a billable trial using authorised non-confidential audio and confirm accuracy personally. If the live mode does not work, clearly identify the scripted demonstration, do not present it as live speech recognition.
