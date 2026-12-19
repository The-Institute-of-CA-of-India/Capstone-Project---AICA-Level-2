# Caption-first layout — 2 November 2026

The old long right-hand settings column is replaced by a full-width horizontal control bar. This is a presentation-only change: server/API integration, model choices, billing, consent, capture and transcript-retention logic are preserved.

## Using it

- On desktop/laptop, Session, Privacy, Caption workflow, Arabic dialect, Microphone and Subtitle size are grouped across the top. Start/Stop, status, timer and microphone indicator are immediately below those dropdowns in the same compact bar.
- **Advanced Settings** expands browser processing (echo cancellation, suppression, AGC), far-field enhancement, voice sensitivity, device refresh, applied-setting feedback, audio diagnostics and room-noise calibration. Close the panel to reclaim screen space; Escape closes it and returns keyboard focus to the Advanced button. It can be opened during capture to see measurements, while the existing configuration locks remain enforced.
- On narrow screens, **Session settings** is a native keyboard-accessible disclosure. Expand to adjust settings; collapse it to read captions. Start/Stop, microphone/status/timer and Advanced remain outside the collapsed menu.
- Captions use the full content width and fit the available viewport height. Resize, mobile browser viewport changes, consent prompts, toolbar wrapping and Advanced expansion update that fit. A 240 px minimum keeps captions usable when settings are expanded; short screens/expanded settings can then require vertical scrolling. Caption text has its own scroll container.
- Copy Transcript, Download Transcript, Clear Transcript and Review Meeting Notes are below the reading area. The full meeting workspace (summaries, minutes, actions, reviewed exports) is below, reachable through Review Meeting Notes. Their behaviour is unchanged.
- Microphone Test and its Back to Majlis button remain accessible in the header/test page. The selected theme persists as before. Consent/retention authorisation stays visible in the main bar when required; it is not hidden inside Advanced.

Microphone selection was moved out of the advanced processing fieldset into its own fieldset. It receives the same disabled state during live capture or microphone tests. Session, privacy, workflow and dialect locks are unchanged; subtitle size remains adjustable while running. No unsupported controls were enabled and no capture is started by opening settings.

## Measured comparison

Measured in the same local Chromium setup with a fresh authenticated no-key Demo / Live-only session and Advanced collapsed. Baseline was branch commit `8a5dded` before the redesign. Widths and heights are rounded to pixels. **Visible height** means the part of the caption stage visible in the viewport without scrolling the whole page; the previous stage had more content below the fold. These are layout measurements, not speech-performance claims.

| Viewport | Before: caption width × visible height | After: caption width × visible height | Visible reading-area ratio |
| --- | --- | --- | --- |
| Desktop 1920 × 1080 | 906 × 375 | 1789 × 664 | 3.5× |
| Laptop 1366 × 768 | 878 × 65 | 1268 × 352 | 7.9× |
| Mobile 390 × 844 | 349 × 56 | 357 × 331 | 6.1× |

The old full stage heights were 470/400/340 px respectively, but much of each stage was initially offscreen. On the laptop the new full stage is 352 px high, all visible, and much wider. Claiming it is taller than the old full 400 px stage would be incorrect; its **usable initially visible area** is substantially greater. On larger desktop screens the stage also gains full height. Consent or expanded settings can reduce remaining caption height; closing infrequently used controls restores it.

## Validation

Existing 41 unit/HTTP tests passed. The expanded 29 Chromium scenarios cover the existing app plus active-session microphone/processing locks, adjustable font size, full-width geometry and independent caption scrolling at 1920×1080, 1366×768, 390×844 and 320×740, each in Light and Dark. They verify no horizontal page overflow, visible status text, closed Advanced by default, mobile disclosure, Enter-to-open/Escape-to-close and focus restoration. Existing consent, note retention, copy/download/clear, API mocks, theme persistence and microphone-exit checks remain covered. No paid API calls or real meeting recordings were used.

Current test-generated screenshots and `artifacts/layout-measurements.json` are local ignored outputs. Physical Windows/iPhone testing remains a device check. There is no new runtime dependency, model or installation step.

## Windows update

1. Stop Majlis with Ctrl+C and close its old browser tab.
2. Safely back up your private `.env`.
3. Extract the latest release ZIP. Copy the **contents of its app folder** over the existing app files, replacing matching application files. Preserve `.env` and the sibling node folder; do not create app/app nesting.
4. Run Launch-Majlis.cmd and refresh the browser. Your password, API key, theme preference and other private settings are retained. Unsaved meeting text from the old page is not migrated; export it before closing.

No setup rerun, API-key change, paid credit purchase or deployment is required for this layout update.
