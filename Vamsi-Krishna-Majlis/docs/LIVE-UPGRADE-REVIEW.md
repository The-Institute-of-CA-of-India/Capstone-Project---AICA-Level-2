# Live interpretation upgrade — feature preview, 3 November 2026

**Current status: dedicated WebRTC integration is implemented on this feature branch; real API/Arabic validation remains pending.** See [DEDICATED-WEBRTC.md](DEDICATED-WEBRTC.md) and [Windows first-test instructions](WINDOWS-STREAMING-FIRST-TEST.md). The pipeline findings below are retained from the initial preview. Work is isolated on `majlis/streaming-interpretation-upgrade`, based on `a4f5af1`. Neither `main` nor `majlis/first-release` is changed. Do not replace your known-working installation without reviewing this preview. No paid API call, deployment or private `.env` access/change was made.

## What the Windows evidence establishes

Your strong unclipped microphone signal, successful connection and English captions establish basic capture/network capability. They do not establish Arabic recognition, correct Arabic text translation, or an acceptable boardroom latency. No recording or provider event trace from that test is available here, so the precise cause of your Arabic failure is **not yet proven**.

### Confirmed pipeline defects and delay paths

| Stage in the existing release | Source finding | Effect / change in this preview |
| --- | --- | --- |
| Capture/quality | 50 ms local spectrum samples; fixed energy/voice-band thresholds; at least three voiced frames required. This is an energy heuristic, not Arabic recognition confidence. Assessment is aligned to received VAD events, with network/processing skew. | Plausible valid-speech rejection, not established as your Arabic failure. Live policy now blocks absent signal, severe clipping and calibrated masking noise; audible uncertainty warns rather than silently discarding every nonconforming spectrum. Local test classification is preserved. |
| WebRTC/VAD | Existing general realtime WebRTC session uses 500 ms silence detection and disables automatic responses. | Both fallbacks wait for turn completion. These settings and the existing models are retained; no promise of 2–3 second onset latency. |
| Bilingual recognition | Only completed source transcripts were handled. Results arriving before `committed` were discarded. The first missing completion could block the queue indefinitely. | Results can be staged before commit; commit order controls display. Missing completions expire after 12 seconds with a visible warning, allowing later turns to continue. Pending source text is bounded to 50 turns. |
| Arabic conversion | Arabic script triggered a second, nonstreaming text request with a 45-second timeout, processed serially. English skipped that request entirely. | Explains why English success cannot verify the Arabic path. New authenticated SSE translation streams tentative English fragments, uses a 15-second upstream deadline, and validates explicit signed numeric tokens before completing. Full source recognition is still required. |
| Interpreter turns | One boolean represented all speech arriving while a response was active; several turns became one pending request. Instructions asked for the latest speech plus any untranslated context. | A bounded FIFO now requests each committed item explicitly via documented `item_reference` input and `conversation: none`. Distinct turns no longer coalesce. Duplicate event/commit IDs are suppressed. |
| Rendering | General interpreter already received deltas; Bilingual rendered only after both complete stages. | Progressive Bilingual output; visible “Live · tentative” label; stable paragraph updates, no scrolling animation, and reading older captions does not force a scroll on every fragment. |
| Stop | Immediately closed the peer and aborted all text work. | Normal connected Live Stop releases microphone/analysis immediately, then drains already-sent work for at most four seconds before existing close/hangup cleanup. Pending connection/permission, Clear, expiry, logout, navigation and errors still stop immediately. Restart remains locked during drain. |

A source-completion failure, a withheld energy decision, a missing queue head, translation-model/account errors, or the previous long text request could each explain Arabic not appearing. Diagnostics now distinguish these stages; none can be labelled the proven cause of the physical test without new evidence. Phone playback can add echo/reverberation and is a separate test from a direct voice.

## Local diagnostics

Open **Advanced Settings → Live diagnostics**. The panel shows capture/connection timing, recent audio activity, speech starts, source/output fragment counts, completed captions, rejection/uncertainty reasons, errors and reconnect attempts. Audio activity without any fragments warns after ten seconds; a speech-start event without English output warns after eight seconds.

In fallback workflows, first-caption and completion medians use up to 100 recent numeric samples. Dedicated streaming shows separate stage/first-fragment/first-display timings and withholds unaligned turn median/p95. p95 appears only with at least 20 samples. These measure received speech-event (or commit) to DOM update/completion, not microphone-to-provider acoustic transport or physical screen paint. Capture, first speech and first received fragment are separately measured from Start. An eight-second warning is a diagnostic threshold, not a latency goal. Connection loss stops capture; restart is explicit. Automatic reconnect/replay is deliberately absent because safe provider resume semantics have not been verified. Its attempt counter therefore stays zero.

Numeric diagnostics contain no transcript, audio samples, credentials or raw provider errors, and are never persisted/uploaded. The optional recent-source preview is a **separate, content-bearing display** for Bilingual testing; off by default, bounded to 600 characters, and cleared on Stop, Clear, logout and exit. It is not included in numeric diagnostic snapshots. Existing Meeting Notes remains explicit temporary retention. Only the theme remains in browser storage.

If audio activity is present but speech starts/source fragments remain zero, investigate VAD/provider source recognition. Source fragments with zero English output indicate the conversion/display stage. Rejection reasons identify local gate decisions. English Bilingual pass-through can legitimately show no translated-output fragments.

## Dedicated translation follow-up

The owner supplied the official Cookbook browser reference. Its pinned source verifies the client-secret and `/translations/calls` WebRTC architecture, Arabic input and the same-output-language omission caveat. The separate adapter is now implemented, with source captions preserving recognisable spoken English, muted playback, passive bounded drain and Cookbook-style local WebRTC close. No undocumented hangup route or general Realtime lifecycle is used.

See [DEDICATED-WEBRTC.md](DEDICATED-WEBRTC.md) for exact contracts, security, termination limits and simulated-versus-live validation. The earlier missing-documentation blocker is resolved for protocol implementation. Actual account access, Kuwaiti/Gulf/financial quality, latency, pricing/cost and physical office compatibility still require testing. Source and target streams are independent and must not be treated as a phrase-aligned financial verifier.

## Windows feature-preview update

Keep your current release as a backup. Export notes, Stop, close tabs, and press Ctrl+C in the server window. Back up the existing app privately. Extract the **feature-preview** ZIP and copy its `app` contents into the existing `Majlis\app`, replacing application files while preserving `.env` and sibling `Majlis\node`. The ZIP contains no private `.env`, Node runtime or new dependency. Do not rerun Setup or change your key/password.

Run Launch-Majlis.cmd, open http://localhost:3000 and press Ctrl+F5. For free testing, keep Demo selected or use Microphone Test. Open Advanced Settings to inspect the new diagnostics. Choose Streaming translation · Preview only for an authorised paid trial after reading the current first-test guide. Existing Live fallbacks use your paid API key if you explicitly select Live and Start; no paid trial was run for you.

This preview is not merged into your release. To roll back, stop it and restore the backed-up application files with the same private `.env` and Node folder.
