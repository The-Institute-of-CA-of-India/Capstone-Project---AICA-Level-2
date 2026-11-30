# Technical Architecture

## Overview

ANA SmartLedger is a single-process Streamlit application. It has no database, no background services and no
persistent storage. Each module has one responsibility, and the UI (`app.py`) calls them in a fixed sequence.

```
                    ┌──────────────────────────── app.py (Streamlit UI) ────────────────────────────┐
 Excel / CSV ──►    │  ① Upload      ② Validate      ③ Analyse        ④ AI Review         ⑤ Export   │
 or demo data       │  data_loader → validator  →  exception_engine → privacy → ai_engine → report_*  │
                    └───────────────────────────────────────────────────────────────────────────────┘
                                                        │                │
                                         session memory only    masked JSON (with consent)
                                                                         ▼
                                                    Google Gemini or OpenAI API (optional,
                                                    chosen in the sidebar; Offline Mode sends nothing)
```

## Modules

| Module | Responsibility | Key functions |
|---|---|---|
| `config.py` | Branding, canonical schema, column synonyms, rule metadata (label, base risk, procedure), `ScrutinyConfig` dataclass | `current_fy_defaults()` |
| `data_loader.py` | Reads CSV/XLSX as text; suggests the column mapping (exact, then partial synonym match); renames to the canonical schema; records the spreadsheet row number | `read_ledger_file`, `suggest_mapping`, `apply_mapping` |
| `validator.py` | Checks the mapping (required fields, duplicate sources); parses dates (day-first) and amounts (`1,23,456`, `(500)`, `₹`); excludes rows with no readable date or ledger; adds `amount` = max(abs Dr, abs Cr) | `validate_ledger`, `parse_amount` |
| `exception_engine.py` | Ten rules → findings; risk classification; finding IDs sorted by risk and then amount; summary metrics with de-duplicated exposure | `run_scrutiny`, `summarise`, `classify_risk` |
| `privacy.py` | `PartyMasker` (reversible tokens), regex scrubbing of PAN, GSTIN, e-mail, phone, IFSC and account numbers, minimal payload builder | `build_ai_payload`, `scrub_identifiers` |
| `ai_engine.py` | Loads prompts; calls Gemini (`google-genai`, JSON mode, temperature 0.2) or OpenAI (`openai`, Chat Completions, JSON mode); retries temporary errors; parses and validates the JSON; runs the hallucination guard; produces the offline template | `generate_ai_analysis`, `call_with_retries`, `is_transient_error`, `generate_offline_observations`, `hallucination_guard` |
| `report_excel.py` | Five-sheet OpenPyXL workbook built in memory | `build_excel_report` |
| `report_pdf.py` | ReportLab A4 report with branded header and footer, and [D] / [AI] / [T] provenance tags | `build_pdf_report` |
| `demo_data.py` | Seeded synthetic ledger (504 rows) with planted exceptions and an expected-results table | `generate_demo_ledger` |

## Key design decisions

1. **Deterministic first, AI second.** Detection and every number are reproducible Python. The LLM is a drafting aid
   that works on the output and never on the raw ledger.
2. **Exposure de-duplication.** Each finding carries `row_id`. Exposure = the sum of `amount` over unique `row_id`s.
   Both the gross flagged amount and the de-duplicated exposure are reported so the difference is visible.
3. **Stable review keys.** Review status is stored against `row_id:category` rather than the finding ID. Changing a
   threshold renumbers the findings, but it does not lose the reviewer's work.
4. **Dependency injection for the AI client.** `generate_ai_analysis(client=...)` lets the tests mock success and
   failure without network access.
5. **Failure never fabricates.** Any API, network or parsing failure raises `AIServiceError`, and the UI shows the
   error. Offline mode is a separate button that the user chooses and that is always labelled as non-AI.
6. **No persistence.** Files are read from memory (`UploadedFile.getvalue()`), and reports are built in `BytesIO`.

## Exception rules (defaults)

| Code | Rule | Base risk |
|---|---|---|
| DUPLICATE | Same date + ledger + party (case-insensitive) + debit + credit; 2nd and later occurrences flagged | High |
| MISSING_NARRATION | Blank or placeholder (`-`, `NA`, `nil`, ...) | Low |
| MISSING_VOUCHER | Blank or placeholder voucher number | Medium |
| LARGE_AMOUNT | > 5 × ledger median (ledger ≥ 5 entries, else overall median) and ≥ INR 10,000 | High |
| ROUND_AMOUNT | ≥ INR 50,000 and a multiple of INR 10,000 | Medium |
| WEEKEND | Saturday or Sunday (configurable) | Low |
| PERSONAL_EXPENSE | Whole-word keyword match in narration, ledger or party | Medium |
| NEGATIVE_AMOUNT | Debit < 0 or credit < 0 | High |
| BOTH_DR_CR | Debit ≠ 0 and credit ≠ 0 | Medium |
| OUT_OF_PERIOD | Date outside the selected period | Medium |

**Risk escalation:** if the amount is at or above materiality, the risk moves up one level, to a maximum of High.

## AI provider integration (v1.0.1)

### Gemini

- SDK: `google-genai` (`from google import genai`), using `client.models.generate_content`.
- Model: `gemini-2.5-flash` by default. It can be overridden with the `GEMINI_MODEL` environment variable.
- Config: `system_instruction` = `prompts/system_prompt.md`, `temperature=0.2`, `response_mime_type="application/json"`.
- The user prompt is `prompts/analysis_prompt.md` with the masked payload JSON inserted.

### OpenAI

- SDK: `openai`, using `client.chat.completions.create`. The client is created with `max_retries=0` and
  `timeout=90`, so that retries are handled in one place.
- Model: `gpt-5.4-mini` by default, an economical "mini" model. It can be overridden with `OPENAI_MODEL`, for example
  with a cheaper "nano" model if one is available on the account.
- Messages: a system message from `system_prompt.md` and a user message from `analysis_prompt.md` with the payload.
  `response_format={"type": "json_object"}` is set.

### Retry policy (both providers)

`call_with_retries()` makes at most **3 attempts**, waiting 2 s and then 4 s. It retries only errors classified as
transient by `is_transient_error()`: HTTP 408, 429, 500, 502, 503 and 504, `UNAVAILABLE` or `RESOURCE_EXHAUSTED`
messages, timeouts and connection errors. Authentication, permission and bad-request errors fail immediately. After the
final attempt, an `AIServiceError` reports the number of attempts and suggests trying later or switching provider.

## Runtime requirements

Windows 11 with 16 GB RAM (about 300 MB used), Python 3.10+, and no GPU or Docker. Internet access is needed only for
the first install and for optional AI calls.
