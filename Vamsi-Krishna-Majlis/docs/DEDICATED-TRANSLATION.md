> Latest feature-branch update: the official Cookbook WebRTC integration is now implemented; see [DEDICATED-WEBRTC.md](DEDICATED-WEBRTC.md). This 2 November investigation remains a historical record.

> 3 November feature-branch follow-up: see [LIVE-UPGRADE-REVIEW.md](LIVE-UPGRADE-REVIEW.md) for the tested protocol layer and remaining WebRTC documentation blocker. The historical release assessment below is preserved.

# Dedicated translation model investigation — 2 November 2026

## Release decision

**The live adapter remains the existing `gpt-realtime` text-only WebRTC interpreter. It has not been renamed or migrated to `gpt-realtime-translate`.** Password-only setup, demo mode and local microphone diagnostics work independently of any provider. No paid API calls were made during this investigation or testing.

The requested migration is conditional on verified service support. Current model/language documentation and pricing could not be retrieved because the environment's enforced outbound policy denied their hosts. Official OpenAI SDK documentation and generated contracts were accessible on GitHub and establish a different translation protocol, but they do not by themselves establish the requested model's Arabic support, account availability or price. Making a speculative migration would risk breaking existing functionality and misrepresenting support. This release therefore blocks using `gpt-realtime-translate` with the old endpoint and clearly records what remains to verify.

## First-party evidence obtained

Read OpenAI's official `openai/openai-node` repository at revision **aab204589e6a512883aa4d1e63dcfafbb4490f62**:

- [Dedicated translation guide](https://github.com/openai/openai-node/blob/aab204589e6a512883aa4d1e63dcfafbb4490f62/docs/realtime-translations.md)
- [Dedicated endpoint binding](https://github.com/openai/openai-node/blob/aab204589e6a512883aa4d1e63dcfafbb4490f62/src/resources/realtime/translations/websocket-binding.ts)
- [Translation session/audio/event contracts](https://github.com/openai/openai-node/blob/aab204589e6a512883aa4d1e63dcfafbb4490f62/src/resources/realtime/realtime.ts)
- [Client-secret resource](https://github.com/openai/openai-node/blob/aab204589e6a512883aa4d1e63dcfafbb4490f62/src/resources/realtime/translations/client-secrets.ts)

| Requirement | Verified official contract | What remains unknown |
| --- | --- | --- |
| Connection | Dedicated `/v1/realtime/translations` WebSocket route with model query; the Node guide uses `OpenAIRealtimeTranslationWS` and optional `ws`. Ordinary API-key Node clients are supported by that entrypoint; browser connections through that entrypoint are not. HTTPS base URL becomes WSS; `intent` is rejected. | Actual account/model access; alternative model-specific WebRTC support is not established here. |
| Input audio | Base64 **24 kHz mono PCM16 little-endian**, appended as `session.input_audio_buffer.append`. Recommended 200 ms chunks; keep sending silence so time is continuous. | Real browser/office-network performance. Existing WebRTC tracks cannot simply be sent as those messages without capture/format conversion. |
| Streaming text | `session.output_transcript.delta` contains append-only translated text fragments; no unconditional spaces should be inserted. | Actual model fidelity and latency. |
| Languages | Output language is a configurable string. Optional source transcription has a separately selected model. | The retrieved guide/types do **not** provide a source-language coverage table or verify Arabic/Kuwaiti/Gulf support for the exact `gpt-realtime-translate` model. An arbitrary string parameter is not proof of language coverage. |
| Output audio | Translation is documented as translated **audio plus transcript deltas**; `session.output_audio.delta` is separate from text. | No text-only output switch is exposed in the retrieved translation session schema. Ignoring playback does not prove output audio is not generated or billed. |
| Custom instructions | Retrieved session schema exposes model and audio input/output settings. | It does **not expose** the existing interpreter's dialect/financial terminology instructions, a custom glossary, generic output modalities or response-creation/VAD controls. Do not copy those settings to the new protocol or silently promise equivalent support. |
| Enhancement | Input noise reduction may be configured or disabled. | Measured far-field Arabic performance and interaction with browser processing. |
| Stop | `session.close` flushes pending output; `session.closed` and transport close complete draining. SDK `finish` bounds drain/cleanup. | Tested interruption behaviour on an actual paid connection. |
| Pricing | No current numerical price was obtained from an official pricing page. | All current units/rates, audio-output charges, context/source-transcription charges, minimums, limits and availability. No fixed price per minute/hour is claimed. |

The old `/v1/realtime/calls` multipart SDP exchange and `response.create`/`response.output_text.delta` events are a different integration. A model-name substitution would be incorrect and is explicitly rejected by the server before any upstream request.

## Documentation access limitations

Read-only requests to these public official pages failed with proxy CONNECT 403 policy denials:

- https://developers.openai.com/api/docs/models/gpt-realtime-translate
- https://developers.openai.com/api/docs/guides/realtime-translation
- https://platform.openai.com/docs/guides/realtime-translation
- https://openai.com/api/pricing/

No paywalls, account restrictions or network controls were bypassed. GitHub's official SDK guide was used as an independently accessible primary source, not as a substitute for a model coverage or pricing page. This branch does not modify the environment's network policy. To complete verification, those documentation hosts must become available through approved environment settings, or the owner can provide their current official documentation. Do not provide API secrets in chat; documentation research needs no secret or paid call.

## What a correct migration would require after verification

1. Confirm the exact model identifier, Arabic→English coverage, current prices and the ability to use translated text without unacceptable audio-output cost. Verify retention, region, duration and account restrictions.
2. Decide how to preserve or honestly replace unsupported dialect/glossary controls. A dedicated translation service may detect Arabic automatically, but Kuwaiti accuracy and financial vocabulary must be measured. An input-language selector must not remain a decorative claim.
3. Implement a new adapter, not an environment-variable rename. For the verified Node WebSocket route, a server-side authenticated relay would keep the long-lived key on the server. Browser capture would need continuous 24 kHz mono PCM16 framing, bounded queues/backpressure, origin/session checks and explicit stop/disconnect cleanup. Its model API supports continuous streaming rather than the existing response-per-VAD-turn logic.
4. Handle `session.output_transcript.delta`, optional source transcripts, output-audio discard/playback policy, errors and graceful close. Keep captions bounded and temporary. Adapt the quality warning policy without breaking the service's requirement to keep input time continuous; do not delete turns or send generic interpreter response events to this protocol.
5. Test the entire wire protocol with an independent fake upstream, then perform a small authorised real-audio trial only after the user approves paid use. No paid test is required for the current no-key release.

No dedicated adapter or new SDK dependency was added in this release. This avoids a partially verified integration being mistaken for a production migration. The current `gpt-realtime` integration retains its existing tests and prompts; its real-world accuracy/latency remain unverified, as documented previously.
