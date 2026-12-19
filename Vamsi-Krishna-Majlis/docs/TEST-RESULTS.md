# Validation record — 1 November 2026

Latest follow-up: see the 3 November microphone-test investigation at the end of this record.

Executed in this cloud checkout on Node 24.19.0:

| Command | Outcome |
| --- | --- |
| `npm ci --ignore-scripts --offline` | Passed; zero external dependencies |
| `npm run check` | Passed; server, client and browser-runner syntax |
| `npm test` | 11 passed, 0 failed, 0 skipped |
| `npm run test:browser` | 11 scenario checks passed in actual local Chromium |
| `git diff --check` | Passed |
| Native `git ls-remote origin refs/heads/main` | Passed through configured proxy |

Browser scenarios use mocked media and a fake provider; they do not consume API credits. They include overlapping committed speech-turn queueing and Stop while microphone permission is pending. Desktop and 390px-wide screenshots were generated in ignored `artifacts/` and visually inspected. This is Chromium mobile emulation, not physical iPhone validation.

The initial restricted execution could not bind loopback ports. Tests were rerun with approved loopback-enabled execution and passed. Documentation requests through the configured proxy returned domain-policy 403 denials. First-party OpenAI SDK source on GitHub was accessible and used for API-contract checks. Maestra documentation and numerical current pricing remain unverified. Research domain additions, install script and start instructions were saved in the cloud environment draft; saving did not apply them to this runtime or deploy the app.

No real audio, paid call, external deployment, repository push or repository-privacy change was performed. CI configuration has been added but not executed on GitHub. No application login password or provider credential is preconfigured; follow README to create your private setup.

## First-use release follow-up

Added optional portable-Windows setup and launch helpers, preserving the existing app code and tests. Reran `npm test`: 13 passed, 0 failed, 0 skipped. Reran `npm run test:browser`: all 11 scenario checks passed. The source directory and all fetched history passed redacted Gitleaks 8.24.3 scans. Repository owner subsequently confirmed private visibility and explicitly authorised pushing a separate release branch. No paid API calls or deployment were made.

## Boardroom capture extension

`npm run check`, `npm test` (20 passed, 0 failed, 0 skipped), and `npm run test:browser` (14 scenario checks passed) completed after the boardroom changes. Existing workflows remain covered. New cases exercise weak/no-signal/clipped/noise-masked synthetic input, exact device constraints, supported processing toggles, bounded upstream VAD/enhancement settings, local meter/calibration/cleanup, and suppressed translation requests/unsolicited captions for inadequate audio. The real Chromium test page uses Web Audio synthetic signals and a mocked provider; no paid API call or physical microphone was used. Source Gitleaks scan reported no detected secrets. Desktop/mobile layouts and the microphone test screenshot were inspected.

Listening range, physical USB/room-feed compatibility, real Arabic intelligibility, latency and 1/2/4/6 m room conditions remain untested. See BOARDROOM-AUDIO.md and BOARDROOM-TEST-PLAN.md. The quality gate is a conservative energy/spectrum heuristic, not a guarantee against recognition mistakes or hallucinations. Offline speech recognition is still proposed, not installed; the demo and local diagnostics require no paid API.

## Password-only release — 2 November 2026

Added password-only first-run setup and a separate local key updater. Tests cover a blank key, preserved password/signing-secret/model/other settings, CRLF, quoted multiline configuration content, duplicate/injected assignments, missing files, symlinks, competing update locks and temporary-file cleanup. Chromium now begins with no key, checks the disabled live option and explicit configuration message, and exercises demo and authorised local microphone diagnostics while counting zero upstream provider calls. The existing configured live flow remains mocked.

Dedicated translation research obtained official SDK connection/audio/text-event contracts, but model coverage/pricing pages remain blocked by network policy. No model-name-only migration was performed. The server rejects gpt-realtime-translate on the legacy adapter before any provider call. See DEDICATED-TRANSLATION.md for verified facts, unknowns and required migration work. No API credits, real credentials, physical Windows install or paid live call were used.

Final validation for this release: `npm run check` passed; `npm test` reported **27 passed, 0 failed, 0 skipped**; Chromium reported **16 passing scenarios**. Two additional interactive Linux pseudo-terminal checks confirmed Enter skips the API key and a later key update preserves all other settings without echoing the supplied fake credentials. These terminal checks are not physical Windows execution. Final directory secret scanning reported no detected leaks. No demo/microphone diagnostic scenario contacted a speech provider.

## Bilingual Meeting Assistant — 2 November 2026

Added explicit Meeting Notes versus default Live-only privacy, complete chronological copy/TXT export beyond the eight-caption display window, confirmed Clear, Stop preservation, session-expiry/page-exit removal, independent bilingual input transcription and Arabic-text translation with English pass-through, optional local/AI summary/minutes/actions, quoted-reference/numeric validation and review-gated Word-compatible RTF / browser PDF printing.

The current existing interpreter remains selectable as fallback. Free demo, no-key setup and local microphone diagnostics remain covered. No dependency/build step was added. Official SDK schema inspection supports input-transcription configuration and structured text outputs; current pricing/model pages still returned network-policy denials. No paid call or confidential audio was used.

Validation includes 41 passing unit/HTTP tests and 22 passing Chromium scenario checks, including out-of-order recognition completions, synthetic language switching, full UTF-8 export with Arabic source text, copy confirmation, Clear cancel/confirm, Stop cancelling pending text work, unsupported financial facts being withheld, separate AI-drafting consent, reviewed RTF download, expiry clearing and zero provider calls for local workflows. Real browser tests still use synthetic media/mock providers. Physical Windows/iPhone/Word/PDF rendering, paid model/account access, actual bilingual accuracy, distance and latency remain unverified.

## Targeted theme and navigation fixes — 2 November 2026

Theme preference alone is now persisted as `majlis.theme=dark|light`. A synchronous same-origin head script applies the root theme before the stylesheet is parsed. Browser tests check saved values, the theme at stylesheet insertion, actual background colours, accessible toggle labels, dashboard/test/Back/logo navigation and reload in both themes. Storage-blocked handling leaves the current-page toggle functional without crashing the app.

Microphone Test has a prominent Back to Majlis button above the page heading. Its same-tab navigation controls synchronously stop test capture; page-exit cleanup remains as a backup. Browser scenarios verify active-track cleanup and the native unsaved-notes warning: Cancel preserves notes and accepting navigation clears them. Only the appearance key remains in localStorage; sessionStorage and persistent meeting-data storage remain unused.

Validation: existing **41 unit/HTTP tests passed**, and the expanded **26 Chromium scenarios passed**, using synthetic audio/mock providers only. Syntax and diff checks passed; secret scanning found no leaks. Server changes are limited to serving the new theme asset; API integration, billing/model configuration and meeting-data retention behaviour are unchanged. Physical Windows/iPhone testing is still a user-device check.

## Full-width caption workspace — 2 November 2026

Presentation-only reflow of existing controls: horizontal toolbar, collapsed Advanced Settings, mobile disclosure, full-width viewport-fitted captions and transcript actions beneath. All original control IDs are retained without duplicates. APIs, models, billing and transcript processing are unchanged; microphone selection keeps its original capture-time restriction through a separate presentation fieldset.

Existing 41 unit/HTTP tests passed; expanded 29 Chromium scenarios passed, including desktop/laptop/390 px/320 px sizes in both themes, full-width geometry, no horizontal scrolling, independent caption scrolling, visible status, active-session locks, mobile settings and keyboard Advanced controls. The measured laptop visible reading area increased approximately 7.9× from the old initially offscreen layout; see CAPTION-LAYOUT.md for the baseline and exact comparison limits. Synthetic sessions/mock providers only; no paid calls, recordings or physical-device range claims. Syntax/diff checks and secret scan passed.

## Microphone-test button investigation — 3 November 2026

Compared `e0585f1` and pre-layout `8a5dded` in Chromium after navigation/reload, in both themes. Both original versions accepted pointer clicks and simulated microphone input with checked consent; the reported true-disabled Windows state was not reproduced. A confirmed pre-existing CSS conflict made the enabled dark button almost unreadable (1.27:1 contrast). Targeted primary colours fix that defect; explicit checkbox/busy/lifecycle state synchronisation and readiness/pending-permission text clarify operation.

Validation: **41 unit/HTTP tests and 31 Chromium scenario checks passed**, plus syntax/diff checks. Added actual pointer/disabled/contrast/meter/track-release checks in both themes after navigation and reload, defensive stale-state recovery, permission denial and pending-request cancellation. Existing main Live/captions, privacy and desktop/laptop/mobile toolbar scenarios remain passing. A CDP navigation timing failure during an initial rerun was addressed by native link pointer activation and bounded context-transition retries in readiness polls. See [MICROPHONE-TEST-FIX.md](MICROPHONE-TEST-FIX.md) for evidence and limits.

Audio was synthetic Web Audio, provider responses mocked, and the browser Linux Chromium. No physical Windows microphone or paid translation was tested. No paid API calls, deployment or private `.env` access/change occurred. API/model/authentication/billing code and `main` remain unchanged.

## Live-pipeline feature preview — 3 November 2026

Isolated on `majlis/streaming-interpretation-upgrade`; the release and main branches remain unchanged. `npm run check`, 58 unit/HTTP tests and 34 actual Chromium scenarios pass, plus diff checks. Provider responses, microphone input and source/English translations are synthetic. No paid API call or private `.env` access/change occurred.

Coverage adds numeric-only diagnostic timing/median/p95, bounded recognition staging and timeout, uncertain-audible versus absent/clipped/noise gate policy, incremental Arabic text translation and SSE/UTF-8 framing, signed/duplicate-figure rejection, authenticated same-origin streaming and cancellation, per-item Interpreter FIFO, immediate capture release with four-second output drain, explicit incomplete display and a locked unverified dedicated connection. Existing demo, local diagnostics, notes, privacy/navigation, light/dark and desktop/laptop/mobile layout checks continue to pass. The dedicated event layer alone is tested for append-only deltas, equal timestamps, duplicate IDs, late final output, drain deadline and a virtual 30-minute stream without text loss. It has no production WebRTC transport.

The ignored numeric artifact `artifacts/simulated-stream-timing.json` measures one browser run after commit with scripted immediate first data and a 700 ms provider-final delay. It is not an acoustic latency or OpenAI benchmark and has no p95. A separate fake-clock 20-sample test checks percentile arithmetic. Real Arabic/Gulf recognition, English/mixed-language dedicated behaviour, physical Windows audio, latency target, published rates, measured cost and actual 30-minute provider stability remain unverified. See LIVE-UPGRADE-REVIEW.md for the official-documentation blocker and ARABIC-ACCURACY-PLAN.md for authorised acceptance testing.

## Dedicated WebRTC integration — 3 November 2026

Completed the separate adapter on `majlis/streaming-interpretation-upgrade` using official Cookbook revision `500df203bbf57d5c9151194c5d341afeda235ef3`. It mints short-lived credentials on the authenticated server, posts browser SDP to the dedicated translation calls endpoint, streams English and original-speech captions, and keeps playback muted. No general Realtime conversation/control lifecycle or borrowed dedicated hangup route is used. Source captions cover English when the model emits no translated English; they are independently labelled and exportable only in authorised Meeting Notes.

Final checks on Node **24.19.0** and Linux Chromium **154.0.8037.57**: `npm run check` passed, **69 unit/HTTP tests passed**, **39 browser scenarios passed**, and `git diff --check` passed. Existing setup, demo, local microphone, Bilingual, Interpreter, notes/export, consent/authentication, theme and horizontal-layout tests remain passing.

New checks cover exact client-secret payload and redacted response, TTL/expiry/rate limits, one active reservation, foreign origins/consent/no-key rejection, cancelled/late setup, correct SDP path/headers, native browser fetch binding/CORS/CSP, muted receiver with no play requests, equal-time fragments/duplicate IDs, English-only/mixed-language fixture streams, immediate microphone release, bounded passive output drain and incomplete marking, malformed events/SDP failure/network loss, server reservation heartbeat, Live-only source privacy and unsaved-source navigation cleanup. The dedicated source lane was checked at laptop/mobile sizes in both themes, including a viewport assertion that spoken English stays visible. Streaming timing deliberately withholds turn-aligned median/p95; it displays Start-to-stage/first-fragment/first-display measurements only.

The browser uses a real Chromium DOM/fetch stack with intercepted provider requests and a **mocked peer connection**, plus synthetic Web Audio microphone input. Server tests inject fake upstreams. No request from these tests reached a real OpenAI API, and no confidential or real microphone audio was used. The official demo's billable smoke script was not run. Actual provider access, SDP/ICE behaviour over office networks, audio-muted live translation, physical Windows/iPhone capture, Kuwaiti/Gulf/financial quality, end-to-end latency, real stability and numerical costs remain unvalidated. See [DEDICATED-WEBRTC.md](DEDICATED-WEBRTC.md) and [WINDOWS-STREAMING-FIRST-TEST.md](WINDOWS-STREAMING-FIRST-TEST.md).

`main`, `majlis/first-release`, private `.env`, API credentials and password were not changed. No deployment or purchase was made. New code adds no dependency or administrator-install requirement.

## English-first source-panel update — 3 November 2026

The owner reports that the preceding `f099ccb` preview translated real Arabic into English on Windows. This follow-up is a presentation change tested with simulated audio/providers; it is not a new paid/live accuracy trial.

Original speech now defaults OFF, including restored pages. `Advanced Settings → Show original speech` can reveal it during capture without reconnecting. Hidden means HTML `hidden` / `display:none` with no layout box. The caption-stage height automatically reuses the space. The source-recognition and translation sessions, credentials/configuration, billing behaviour, consent and retention remain unchanged; the server diff only serves a new local presentation helper.

Recognised Latin-script sentences are shown as labelled original text inside the main caption area while the full source panel is hidden. Arabic/mixed sentences are not stripped into out-of-context financial fragments; the complete source remains available behind the toggle. Source recognition and translation use independent paragraph references and the same bounded display window. No extra transcript records or persistent storage are created. Visible-source timing is recorded only when source text is actually displayed. See DEDICATED-WEBRTC.md for the conservative filter's limits.

Validation: `npm run check`, **76 unit/HTTP tests**, **41 browser scenarios**, and diff checks passed. Coverage includes Arabic output, English-only source with no model translation, English after an Arabic sentence, concurrent source/translated deltas, single-entry source export, default-off/page restoration, repeated live show/hide, unchanged provider/SDP/microphone call counts, Stop/track cleanup, Clear/navigation privacy, modes and both themes. Source-panel geometry is zero when OFF; no horizontal scrolling was found in the tested laptop/mobile layouts. In the simulated Meeting Notes comparison, caption height was **302 px OFF / 162 px ON at 1366×768**, and **177 px OFF / 96 px ON at 390×844**, in both themes. These are layout measurements, not translation latency/accuracy measurements.

Linux Chromium used synthetic Web Audio and a mocked peer connection, with every browser provider URL intercepted and server fetches injected. No paid API call, physical Windows/iPhone retest, purchase or deployment occurred. The private `.env` was not read or modified. Main and the working release branch remain unchanged. See WINDOWS-ORIGINAL-SPEECH-UPDATE.md for simple replacement steps.

## Render preparation — 4 November 2026

Repository inspection verified that package.json, package-lock.json and server.js are at the Git root. Existing HOST/PORT support and the minimal health endpoint were retained; startup now validates the listening port, requires explicit production HTTPS APP_ORIGIN, rejects non-production Render mode and checks APP_ORIGIN against Render's supplied external URL. Node 24.19.0 is pinned for hosting. No forwarded-header trust, new dependency, storage layer or translation-model change was added.

Validation: syntax/diff checks, **80 unit/HTTP tests** and **41 simulated Chromium scenarios** passed. New tests exercise the actual production entrypoint in a temporary directory, assigned-port/0.0.0.0 binding, missing-security startup failure, origin mismatch, health data minimisation, Secure/HttpOnly/SameSite cookies over a simulated proxy HTTP hop, forged forwarded headers and authenticated no-store ephemeral credentials without exposing the permanent key. Existing Windows defaults, all caption workflows, hidden Original speech, privacy, microphone/Stop and mobile layouts remain covered.

No Render service was created/deployed, no TLS or actual iPhone/Safari/mobile-network trial occurred, and no paid OpenAI API call or purchase was made. Upstreams/media/peer connections in tests remain synthetic. Existing private .env and credentials were not read or modified. See RENDER.md for the exact manual settings and limitations.
