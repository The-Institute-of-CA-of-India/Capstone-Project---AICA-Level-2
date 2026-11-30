# Changelog

## v1.0.1

- Added OpenAI as an alternative AI provider (`openai` SDK, Chat Completions, JSON mode). It uses the same prompts,
  masking, consent and hallucination guard as Gemini.
- Added a sidebar **AI provider** dropdown: Gemini, OpenAI or Offline Mode.
- Added `OPENAI_API_KEY` and `OPENAI_MODEL` environment variables. The default model is `gpt-5.4-mini`.
- Added limited automatic retries for temporary API errors (503, 429, other 5xx, timeouts and connection errors):
  3 attempts with 2 s and 4 s back-off. Non-transient errors are not retried.
- `run.bat` now reinstalls dependencies automatically when the version changes.
- Added 22 tests (64 in total). Updated `requirements.txt`, `.env.example`, the README and the documentation.
- The exception engine and UI layout are unchanged.

## v1.0.0

- Initial capstone release.
