> Historical initial design (1 November). The current bilingual/Meeting Notes design supersedes its no-export/clear-on-Stop behaviour; see MEETING-ASSISTANT.md.

# REA: evidence, requirements, architecture

Prepared 1 November 2026. This is an original implementation from observable requirements, not proprietary code or a reproduction of Maestra's interface.

## 1. Evidence and verification boundary

The REA process used here is: identify observable jobs → compare capabilities → define independent contracts → implement → test → record uncertainty. Initial sandbox requests could not reach the proxy. Retrying through the configured proxy confirmed domain-policy denials for the Maestra and OpenAI documentation/pricing sites. Official OpenAI SDK source was accessible on GitHub and the implemented contract was checked against it. No current competitor page contents or prices could be independently verified. The following comparison is a requirements map and provisional research, not a claim of a completed live competitor audit.

| Capability | Maestra public-product benchmark (requires current verification) | This application |
| --- | --- | --- |
| Live speech captions and translation | Advertised live transcription/translation product category | Continuous English text from microphone audio using OpenAI Realtime |
| Multiple languages | Multilingual product category; exact counts unverified | Arabic → English; Gulf, Kuwaiti and general Arabic prompt profiles |
| Caption presentation | Live captions; exact controls unverified | Adjustable type, light/dark theme, responsive caption stage |
| Sharing, team access, export/history | Exact current feature availability unverified | Deliberately omitted for single-user privacy |
| Free evaluation | Current trial terms unverified | Offline scripted demonstration, no microphone or paid service |
| Dialect accuracy and latency | No independently verified measurements | Must be measured with authorised representative recordings |

Public sources to verify when networking works:
- https://maestra.ai/tools/live-transcription
- https://maestra.ai/tools/live-translation
- https://maestra.ai/pricing
- https://platform.openai.com/docs/guides/realtime
- https://platform.openai.com/docs/guides/realtime-webrtc
- https://platform.openai.com/docs/guides/realtime-transcription
- https://platform.openai.com/docs/guides/speech-to-text
- https://openai.com/api/pricing/
- https://platform.openai.com/docs/guides/your-data
- https://learn.microsoft.com/azure/ai-services/speech-service/speech-translation
- https://azure.microsoft.com/pricing/details/cognitive-services/speech-services/
- https://cloud.google.com/speech-to-text/docs/streaming-recognize
- https://cloud.google.com/speech-to-text/pricing
- https://cloud.google.com/translate/pricing

## 2. Service decision

| Option | Design fit | Constraints / pricing status |
| --- | --- | --- |
| OpenAI Realtime, WebRTC, text output | Low transport overhead; contextual Arabic/English understanding; server-created session; chosen adapter | Generative translation, not certified interpretation; text-only output avoids synthesised speech. Current model availability, schema, token prices and region availability need live verification. Audio input + text input/output tokens are billable; do not assume a fixed cost per minute. |
| OpenAI dedicated Realtime Translation API | Official SDK verifies continuous translation, translated transcript deltas, target-language configuration and optional source transcript | Current model identifiers, language coverage, pricing and text-only suppression are not established by retrieved types. The exposed configuration includes translated audio plus text. Not implemented pending account verification. |
| OpenAI realtime transcription + text translation | Separates source transcript from translation; easier terminology evaluation | Two stages and more latency; not implemented. Verify current transcription models and minute/token rates. |
| OpenAI audio translations endpoint | Historically Whisper translates speech into English | File-oriented, not a native continuous live transport; segment boundaries add latency. Current pricing unverified. |
| Azure Speech Translation | Dedicated streaming speech translation, Arabic locales | Verify ar-KW support for the exact recognition/translation feature and region; SDK and account integration needed. Current per-hour rates unverified. |
| Google streaming STT + Cloud Translation | Independent recognition and translation | Two stages, explicit locale and financial glossary evaluation needed. Current minute/character rates unverified. |
| Local Whisper-family engine | No cloud audio transfer, possible offline use | Laptop CPU latency and model downloads; iPhone needs a separate server. Not included in demo. |

No claims of Kuwaiti benchmark accuracy or current pricing have been validated. Before enabling paid use, check official rates, project budget alerts, account retention settings and model access. Budget alerts may not be hard caps. Measure costs from actual account usage. Suggested acceptance experiment: 20–30 authorised short Gulf/Kuwaiti utterances, code-switching, KWD amounts, bps, EBITDA, names, negations; bilingual reviewer scores meaning and numerical fidelity; measure end-of-speech to final-caption p50/p95. Suggested target p50 <2 s and p95 <5 s, not measured guarantees. Financial decisions require source verification.

## 3. Architecture (before implementation)

Browser (Windows Edge/Chrome or iPhone Safari, HTTPS)
→ single-user password login → signed HttpOnly SameSite session cookie
→ explicit meeting-authorisation checkbox → browser microphone permission
→ POST authenticated SDP to Node server
→ server attaches secret API credential and creates OpenAI Realtime call
→ browser exchanges audio and text events directly with OpenAI over encrypted WebRTC.

The server serves original static assets, authenticates every API operation, validates origin, bounds input, rate-limits login, limits simultaneous calls to one, and sends only SDP back to the browser. Long-lived API credentials never enter client assets. OpenAI's realtime model is instructed to translate speech into English and preserve mixed English and financial terms. Server VAD commits each turn; the browser queues response requests so overlapping turns do not lose their response trigger. Captions require turn boundaries; long continuous speech delays output. Partial text deltas update the active caption; final turns become temporary on-screen context. Browser Stop/page exit stops tracks and requests call termination. A server-side call timer limits unattended sessions to 30 minutes. Sessions are not reconnectable; network loss requires explicit restart.

No database, analytics, transcript export, service worker, external fonts or recording files. Audio is transmitted to the provider only in live mode. Captions reside in bounded browser memory, clear on Stop/logout/page exit, and are never sent back to this app server. Provider retention is separate: this application cannot promise zero provider retention. Verify contractual controls before confidential meetings. Demo uses local scripted text and never invokes getUserMedia.

Trust boundaries: internet login → authenticated app; server → OpenAI; authorised user's microphone → OpenAI. Input speech is untrusted and may contain prompt-injection attempts: instructions constrain behaviour but cannot guarantee faithful translation under adversarial speech. Do not use it as an autonomous financial assistant.

## 4. Delivery and validation

Zero third-party runtime dependencies, Node 24+, Node's test runner. Tests cover password validation, authenticated sessions, CSRF/origin checks, throttling, upstream failure, session privacy and realtime request contract with a fake provider. Browser smoke tests exercise demo, settings and login without paid APIs. Real microphone/WebRTC, physical iPhone/Windows compatibility, dialect quality, live cost and remote repository privacy remain manual checks until credentials, devices and working network are available. No deployment or purchase is authorised.

## 5. Verified first-party API evidence

Read on 1 November 2026 from OpenAI's public SDK, not from a third-party summary:
- https://github.com/openai/openai-node/blob/master/src/resources/realtime/calls.ts — POST multipart SDP/session creation; SDP response; POST `/realtime/calls/{id}/hangup`; `gpt-realtime`, `gpt-realtime-mini` and newer model identifiers appear in the types. Types do not establish account access or recommended pricing.
- https://github.com/openai/openai-node/blob/master/src/resources/realtime/realtime.ts — text-only output, VAD controls, far-field noise reduction, disabled tracing; documentation warns that automatic turn response creation may fail while a previous response is active, so this app serializes requests.
- https://github.com/openai/openai-node/blob/master/src/resources/realtime/translations/client-secrets.ts — dedicated `/realtime/translations/client_secrets` capability. Its session types describe continuous input audio → translated audio/transcript deltas and target language. This is a separate API from this app's text-only interpreter adapter.

The model selection remains configurable rather than assuming the newest identifier is available or cheapest. Continuous Translation warrants comparison with the interpreter adapter once current coverage, pricing and account access are verified. Current public pricing verification is still blocked; no per-minute estimate is substituted.
