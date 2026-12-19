# Dedicated streaming translation — feature preview, 3 November 2026

**Implemented on `majlis/streaming-interpretation-upgrade`. The owner reports successful real Arabic-to-English captions on Windows in the previous preview. This English-first UI update is tested with simulated audio/providers; broader Kuwaiti/financial accuracy and physical-device acceptance remain pending.** Existing Bilingual and Interpreter workflows are preserved. `main`, `majlis/first-release`, the private `.env`, password and existing model configuration are unchanged. No paid API call, purchase or deployment was made.

For installation and a short personal trial, read [WINDOWS-STREAMING-FIRST-TEST.md](WINDOWS-STREAMING-FIRST-TEST.md).

## Verified primary sources

Protocol reference: official OpenAI Cookbook revision **`500df203bbf57d5c9151194c5d341afeda235ef3`**:

- [Guide source](https://github.com/openai/openai-cookbook/blob/500df203bbf57d5c9151194c5d341afeda235ef3/examples/voice_solutions/realtime_translation_guide.mdx): API/session basics, browser WebRTC architecture, mixed-language caveat, supported languages and terminology limitations.
- [Client-secret implementation](https://github.com/openai/openai-cookbook/blob/500df203bbf57d5c9151194c5d341afeda235ef3/examples/voice_solutions/realtime_translation_guide/browser-translation-demo/src/session.js): request/response fields and `gpt-realtime-whisper` input transcription.
- [Browser implementation](https://github.com/openai/openai-cookbook/blob/500df203bbf57d5c9151194c5d341afeda235ef3/examples/voice_solutions/realtime_translation_guide/browser-translation-demo/src/public/app.js): SDP exchange, `oai-events`, remote audio, transcript events and transport-close Stop.
- [Official SDK translation contracts](https://github.com/openai/openai-node/blob/13be5ddc26eff9e383c494d393813c131a435086/src/resources/realtime/realtime.ts): append-only fragments, alignment timestamps and client-secret expiration semantics.

The public rendered guide/model sites remain unavailable under this environment's network policy. The Cookbook's own public source was read through allowed GitHub access; no access controls were bypassed. Its demo was not executed, dependencies were not installed, and its billable smoke script was not run. Majlis adapts the documented wire protocol to its existing private server and physical-microphone flow; it does not adopt the demo's tab capture, audio mix or content-bearing event logs.

The guide explicitly lists **Arabic** among over 70 automatically detected input languages and **English** among 13 outputs. This establishes documented general Arabic support, not measured Kuwaiti/Gulf dialect accuracy. The guide also states there are no custom prompts, glossaries, pronunciation guides or voice-selection parameters. Majlis sends none of those. Dialect and VAD controls are disabled for this workflow; they still apply to fallbacks. No financial-accuracy guarantee is made.

## Architecture

```mermaid
sequenceDiagram
    participant U as Authorised user
    participant B as Majlis browser
    participant S as Private Node server
    participant O as OpenAI translation API
    U->>B: Live + Streaming + authorisation + Start
    B->>U: Browser microphone permission
    B->>B: Selected audio track, peer, oai-events, SDP offer
    B->>S: Authenticated POST /api/translation/session
    S->>O: POST /v1/realtime/translations/client_secrets
    Note over S,O: Permanent key stays on server; model gpt-realtime-translate; output en
    O-->>S: Short-lived secret
    S-->>B: Secret and expiry only (no-store)
    B->>O: POST /v1/realtime/translations/calls (application/sdp)
    Note over B,O: Bearer short-lived secret
    O-->>B: SDP answer
    B->>O: Continuous microphone media track
    O-->>B: Output transcript deltas and source transcript deltas
    Note over B: Translated audio receiver stays muted; no playback requested
    U->>B: Stop
    B->>B: Stop microphone immediately; passively drain up to 4 seconds
    B->>B: Close data channel, peer and remote audio resources
    B->>S: Clear local session reservation
```

`server.js` adds an authenticated same-origin secret broker. It fixes the dedicated model and English output independently of `OPENAI_REALTIME_MODEL`, requests `gpt-realtime-whisper` source transcription and selected far-field reduction, and asks for a **60-second** secret lifetime using documented `expires_after`. It returns only `{client_secret, expires_at}` with `Cache-Control: no-store`, never a provider session dump or permanent key. One active live reservation and three mint attempts per signed-in user per minute limit accidental duplicate connections. Invalid, expired or late cancelled responses are withheld; provider errors are redacted. No `.env` change is needed.

`public/translation-webrtc.js` uses the selected physical microphone stream, `RTCPeerConnection`, the `oai-events` channel and a direct SDP POST with the short-lived secret. The CSP permits the exact translation calls path, not arbitrary OpenAI browser API access. Redirects are rejected. Setup has a bounded deadline, released after connection so that its timer cannot terminate a healthy ongoing session. Temporary credentials are local to setup, are not retained on the adapter, and are never written to DOM, storage, logs or files. An authenticated browser can necessarily observe its short-lived request credential in developer tools; the permanent server key is never sent to it.

The `TranslationStream` layer receives `session.output_transcript.delta` and `session.input_transcript.delta`. It appends fragments without invented spaces, preserves multiple distinct deltas sharing an `elapsed_ms`, suppresses repeated event IDs, and bounds display chunks without truncating text. The ordered WebRTC channel defines each stream's order; timestamps are alignment metadata, not unique IDs. No general Realtime `response.create`, conversation lifecycle, audio-buffer commit or WebSocket-only close control is used by the dedicated WebRTC adapter. No local PCM conversion or extra package is required.

## English and mixed Arabic-English

The Cookbook warns that speech already in the selected output language may produce no translated output. **Source transcription therefore remains enabled**, with the same API configuration and possible recognition charges as before. The large Original speech panel is now **OFF by default** and has no layout box when hidden. Enable **Advanced Settings → Show original speech** to inspect the full bounded source view. The switch is local, works during capture without reconnecting, and is not saved in browser storage; a fresh/restored page starts OFF.

When it is OFF, recognisable Latin-script sentences from the source stream are shown directly in the main caption area, labelled **Original · recognised text**. They remain source recognition, not model-generated translation. Translation and recognition use separate paragraphs, so concurrent deltas cannot overwrite each other. The display remains bounded to eight recent paragraphs and follows newly received text; the extra display copy creates no transcript entries and makes no API requests.

The presentation filter is deliberately conservative, **not language identification**: Latin-script text in another language could also appear with the original-text label. Sentences containing Arabic or other non-Latin letters are not mined for isolated English words/amounts, since doing so could drop a negation or other context. Independent English sentences after Arabic can still appear. For within-sentence mixed speech, Arabic names in an English sentence, numeric-only source or ambiguous recognition, use Show original speech to inspect the complete source; those units are not silently reinterpreted as English translations. A provisional source sentence that later becomes mixed can retract its inline presentation while the full raw source remains available. Recognition can still be wrong, and financial figures need review.

The optional full source view and the translated stream are independently timed, not phrase-aligned. Toggling the view does not disable source recognition, change either protocol stream or alter consent/retention. It changes presentation only. A missing-translation warning now points to the Advanced Settings toggle and the fallback workflow rather than to an always-visible panel.

In Live-only mode, the translated and source streams keep only bounded recent screen content in memory. In explicitly authorised Meeting Notes, finalised display chunks from both streams can be retained temporarily and exported. Source entries are labelled **ORIGINAL SPEECH — UNTRANSLATED**; interrupted chunks carry **INCOMPLETE**. Recorded times are local caption arrival times, not exact acoustic onset. Copy, Download, Clear, expiry and sign-out continue to use the existing controls. Nothing is saved automatically. Partial Meeting Notes also trigger the unsaved-text navigation warning.

Optional recent-source diagnostics remain separate from the display toggle and clear on Stop/exit. Numeric diagnostics contain only stage/count/timing data. The dedicated protocol does not expose the fallback's VAD turn/final-text lifecycle; the panel shows Start-to-capture, connection, first source/English fragment and first source/English display times. It deliberately withholds turn-latency median/p95 for this continuous stream; these are not speech-aligned end-to-end measurements. Display chunk boundaries are local presentation boundaries. Do not treat them as provider-confirmed utterance completion or financial validation.

## Muted audio and exact Stop behaviour

The remote audio track is negotiated and received normally. Its local `Audio` element is **muted, volume zero and not autoplaying**; Majlis never calls `play()`. It does not disable the input track, remove the remote receiver, ask for an unsupported text-only modality or change session settings when muting. Local speaker muting is separate from media transport and data-channel captions. Unit/browser simulations verify that text continues while the receiver is muted. Actual provider behaviour still requires the live trial.

Discarding playback does **not** establish that generated audio is free. This is a speech-to-speech model with transcript output; no verified text-only billing switch is used. Current numerical prices and actual cost per minute were not obtained here. Check the official model/pricing page and actual account usage before longer sessions, including source transcription.

The official browser example's Stop closes the data channel and peer, stops capture and releases audio resources. It provides **no demonstrated dedicated HTTP hangup route or guaranteed WebRTC transcript-flush acknowledgement**. Majlis follows this transport-close mechanism and does not borrow `/v1/realtime/calls/{id}/hangup`. Its normal connected Stop first stops microphone tracks/analysis synchronously, then accepts already-sent caption events for at most four seconds, and closes the data channel/peer/remote audio. No `session.close` event is sent over WebRTC. When the wait ends without a provider terminal event, the final chunks are visibly incomplete; a passive wait cannot guarantee delivery of the last words.

Errors, pending setup cancellation, logout, expiry and page exit close immediately. Internal navigation pauses capture synchronously even if a subsequent unsaved-notes warning is cancelled; the notes remain available and Start can be used again. Browser permission cannot be programmatically dismissed, but a late-acquired microphone track is stopped by the existing generation guard. Connection failures never trigger automatic reconnect, replay or a second paid session.

The server clears only its local dedicated reservation; it does not claim remote termination confirmation. A five-second same-origin heartbeat closes the browser peer if the server reservation/login ends or cannot be verified. Browser session timers keep the existing 30-minute limit. Credential expiration only limits new connection creation; it does not revoke an already established provider session or guarantee a billing cap. Physical disconnect behaviour and account usage after Stop remain real-service validation items.

## Validation and remaining acceptance work

See TEST-RESULTS.md for current executed counts. All development tests use fake provider responses and synthetic audio. The browser suite intercepts every `api.openai.com` request before it can leave Chromium, including preflight; the server uses an injected fake fetch. There is no real OpenAI translation call in these tests.

Coverage includes authenticated minting, consent, origin/size checks, no-key handling, redaction, retry limiting, old-model guard, exact dedicated SDP route/headers/body, expiry, cancellation, native browser fetch/CORS/CSP, muted receiver properties with zero play calls, English-only source coverage, mixed Arabic-English fixture text, append-only equal-time fragments, ID deduplication, late captions during Stop, incomplete marking, failure cleanup, reservation revocation, unsaved-source navigation, Live-only privacy, exports and both themes/layouts. A browser-only bug involving native `fetch` receiver binding was found and fixed; Node mocks alone did not expose it.

**Remaining acceptance work (beyond the owner’s reported Windows Arabic success):** independent validation of this UI revision against the real provider, broader account/region/office-network compatibility and physical iPhone capture; Kuwaiti/Gulf recognition/translation; fidelity of English/mixed speech, financial terms, figures/negations and names; acoustic latency/2–3 second goal; real long-session stability; actual costs and post-disconnect billing. A fluent reviewer and the authorised [accuracy plan](ARABIC-ACCURACY-PLAN.md) are still needed. No software can recover speech that the microphone/room fails to capture.
