# AI Tools and Prompts

## AI tools used in the solution

| Tool | Role | Where |
|---|---|---|
| Google Gemini (default model `gemini-2.5-flash`) through the `google-genai` Python SDK | Interprets the masked exception register and drafts working-paper text | `modules/ai_engine.py` |
| OpenAI (default model `gpt-5.4-mini`, an economical "mini" model) through the `openai` Python SDK, Chat Completions with JSON mode, added in v1.0.1 | Same role, as an alternative when Gemini is unavailable | `modules/ai_engine.py` |

The provider is chosen in the sidebar (**Gemini / OpenAI / Offline Mode**). Both providers receive **exactly the
same** system prompt, task prompt and masked payload, and their output passes through the same JSON validation and
hallucination guard.

Neither provider is used for data validation, exception detection, risk classification, calculations or report
formatting. All of those are deterministic Python.

## What the AI produces

The output is a single JSON object with six keys. Each key appears in the UI and in the reports, marked as [AI].

| Key | Content |
|---|---|
| `executive_summary` | A paragraph of 80–150 words, using only the metrics supplied |
| `observations` | 3–6 professional observations that refer to finding IDs or categories |
| `accounting_implications` | 2–5 general implications, each conditional on verification |
| `verification_procedures` | 3–6 recommended procedures |
| `client_queries` | 3–8 `{finding_ids, query}` objects, prioritising High-risk findings |
| `corrective_actions` | 2–5 actions, each expressly subject to verification |

## System prompt (`prompts/system_prompt.md`)

The system prompt sets the following rules:

1. Use only the input JSON.
2. Do **not** calculate, total, average or estimate anything. Quote figures exactly as given.
3. Do **not** invent values, dates, IDs, parties or ledgers.
4. Do **not** cite any law, section, rule, standard, Ind AS or SA.
5. Treat findings as indicators and use cautious language. Never allege error or fraud.
6. Use masked party tokens exactly as given.
7. Refer only to finding IDs that appear in the input.
8. State where the information is insufficient.
9. Write in professional Indian-English.
10. Return only the JSON object.

## Task prompt (`prompts/analysis_prompt.md`)

The task prompt defines the exact output schema and its length limits, repeats the critical rules, and contains the
`{payload_json}` placeholder. Python fills the placeholder with the masked payload.

## Prompt-engineering techniques applied

| Technique | Implementation |
|---|---|
| Role and context setting | "assistant supporting a Chartered Accountant ... you interpret, you do not audit" |
| Explicit negative constraints | Numbered prohibitions on calculation, invention and citation |
| Structured output | JSON schema in the prompt plus `response_mime_type="application/json"` (Gemini) or `response_format={"type": "json_object"}` (OpenAI) |
| Grounding | Python computes the metrics and the model may only quote them |
| Low temperature | `temperature=0.2` for Gemini. OpenAI uses the model default, because some current OpenAI models accept only their default temperature |
| Resilience | Limited automatic retries (3 attempts, 2 s then 4 s back-off) for temporary errors only: 503 UNAVAILABLE, 429, other 5xx, timeouts and connection errors. Authentication and bad-request errors fail immediately |
| Data minimisation | Only the top N findings (default 40, maximum 100) and aggregates are sent |
| Output verification | `hallucination_guard()` checks the output for finding IDs and figures not in the input, and for statutory references |

## Example payload item (masked)

```json
{
  "finding_id": "EXC-0001",
  "category": "Unusually large for ledger",
  "risk": "High",
  "amount_inr": 300000.0,
  "date": "2025-08-22",
  "ledger": "Advertisement",
  "party": "Party-001",
  "flags_on_same_transaction": 2,
  "rule_reason": "Amount INR 3,00,000.00 is 30.4x the median of 'Advertisement' (25 entries) of INR 9,872.24 (threshold 5x)."
}
```

## Hallucination guard

After the response has been parsed:

- Any `EXC-####` ID that was not in the payload is flagged.
- Any figure of four or more digits that does not occur in the payload is flagged. Years from 1900 to 2100 are ignored.
- Text matching `section`, `Ind AS`, `AS-n`, `SA nnn` or `rule n` is flagged as a possible statutory reference.

Warnings are shown in the UI and printed in both reports.

## Offline mode

When no API key is available, or the user selects **Offline Mode** in the sidebar or clicks the offline button, `generate_offline_observations()` builds the same six
sections from deterministic templates. The result carries `source="offline_template"`. It is labelled **"OFFLINE MODE
- deterministic template observations (NOT AI-generated)"** in the UI, in the Excel workbook and in the PDF, where it
is tagged [T].

## AI tools used during development

This project was developed with help from an AI coding assistant, Claude Code, for scaffolding, implementation and test
writing. The developer reviewed, ran and validated every output. This is disclosed for transparency, in line with the
course's responsible-AI principles.
