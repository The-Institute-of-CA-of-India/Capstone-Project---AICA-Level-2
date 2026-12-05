# InsureGuard AI API

FastAPI service that reads policy wording PDFs and incident report emails with Claude.

| Endpoint | What it does |
| --- | --- |
| `POST /analyse-policy` | One PDF in; sum insured, period, deductibles, sub-limits, exclusions, warranties, conditions and claim notification period out. Every item has its verbatim `source_clause` and `page`. Saves to `policy_analyses`. |
| `POST /compare-policies` | Two PDFs in (old and new); a list of changes with `field`, `old`, `new`, `direction` (broader / narrower), `rating` (High / Medium / Low) and a one-line `reason` from the insured's point of view. |
| `POST /extract-incident` | JSON incident report email in; `date_of_loss`, `location`, `cause`, `description`, `estimated_loss` and `policy_reference` out, each with its verbatim `source_text` from the email (`page` is 1) or null when the email does not say. Saves nothing: the n8n incident intake workflow does that. |
| `POST /save-analysis` | JSON `{"analysis": …, "policy_id": "…"}`. Saves an analysis returned earlier, for example one whose policy number matched no policy, against the policy the user picks. No Claude call. |
| `GET /health` | Shows the model and whether the Claude key and Supabase are configured (no secret values). |
| `GET /docs` | Interactive API docs (Swagger UI). |

All data in this project is synthetic. Try it with the sample wordings in [`samples/`](../../samples).

## Setup

Needs Python 3.10 or later. From the repo root, in PowerShell:

```powershell
cd services/ai-api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # runtime + test dependencies
```

Settings are read from the **repo-root `.env`** (variables already set in your shell take precedence):

| Variable | Needed for |
| --- | --- |
| `ANTHROPIC_API_KEY` | Every analysis. Without it the endpoints return `503 ai_not_configured`. |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Saving to `policy_analyses`. Without them analyses still work and the response says it was not saved. |
| `AI_API_MODEL`, `AI_API_EFFORT`, `AI_API_MAX_UPLOAD_MB`, `AI_API_MAX_PAGES`, `AI_API_MAX_OUTPUT_TOKENS`, `AI_API_CORS_ORIGINS` | Optional. Defaults: `claude-opus-5-5`, `high`, `10`, `300`, `32000`, `http://localhost:3000,http://127.0.0.1:3000`. |

## Run

```powershell
uvicorn app.main:app --reload --port 8000
```

Then open http://localhost:8000/docs, or call it from another terminal:

```powershell
curl.exe http://localhost:8000/health
```

```powershell
curl.exe -X POST http://localhost:8000/analyse-policy -F "file=@../../samples/property_policy_2025-26.pdf" -F "save=false"
```

```powershell
curl.exe -X POST http://localhost:8000/compare-policies -F "old_file=@../../samples/property_policy_2025-26.pdf" -F "new_file=@../../samples/property_policy_2025-26_variant.pdf" -F "save=false"
```

```powershell
$email = @{ subject = "Incident report: fire at Suvarnarekha terminal, policy IG/OFF/2025-26/0001"; body = "A fire broke out in the pump house at about 02:30 on 10 March 2026. Our first estimate of the loss is INR 6.5 crore."; sent_at = "Wed, 11 Mar 2026 09:15:00 +0530" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/extract-incident -ContentType "application/json" -Body $email | ConvertTo-Json -Depth 5
```

(`curl.exe`, not `curl`, because `curl` is an alias in Windows PowerShell.)

## Test

The tests use a fake Claude client and a fake database, so they are free and need no keys:

```powershell
python -m pytest -q
```

## Request fields

`POST /analyse-policy` (multipart form):

| Field | Required | Notes |
| --- | --- | --- |
| `file` | yes | PDF, up to 10 MB, with a text layer (scanned images are rejected). |
| `policy_id` | no | `policies.id` to save the analysis against. If omitted, the extracted policy number is matched to `policies.policy_no`. |
| `save` | no | `true` (default) or `false`. |

`POST /compare-policies` takes `old_file` and `new_file` (required), and optional `old_policy_id`, `new_policy_id` and `save`.

`POST /extract-incident` (JSON body):

| Field | Required | Notes |
| --- | --- | --- |
| `subject` | one of subject or body | Email subject. |
| `body` | one of subject or body | Plain-text body. Subject and body together up to 50,000 characters. |
| `body_html` | no | HTML body, used only when `body` is empty (tags are stripped). |
| `sender` | no | From address. |
| `sent_at` | no | ISO 8601 or the email `Date` header (RFC 2822). Used to resolve "yesterday" and to check the date of loss is not after the email. |
| `message_id` | no | Echoed back in `email.message_id`, so the caller can avoid drafting the same email twice. |

Each returned item looks like `{"value": …, "source_text": "…", "page": 1, "provenance_check": "verified"}`; `date_of_loss` and `estimated_loss` also have `as_written`. `estimated_loss.value` is whole rupees (INR 6.5 crore = 65000000). `missing` lists the items with no value, and `warnings` lists quotes not found in the email and implausible dates (after the email was sent, or over a year before it). The email is passed to Claude as data inside tags, and the prompt tells it to ignore instructions in the email.

## How it works

1. **Upload checks.** The file must be named `.pdf`, sent as a PDF content type, start with a `%PDF` header and be at most 10 MB (checked while reading, before the whole file is held in memory). Encrypted, damaged or image-only PDFs get a clear `422`.
2. **Text extraction.** pdfplumber extracts the text of each page. It is sent to Claude with `=== PAGE n ===` markers inside `<document>` tags, and the prompt tells Claude to treat the document as data, not instructions.
3. **Structured output.** Claude (`claude-opus-5-5`, adaptive thinking, effort `high`) returns JSON that must match a Pydantic schema (`app/schemas.py`). Responses are streamed so long outputs don't time out. Claude fills one flat list of clauses, each tagged with a category (`deductible`, `sub_limit`, `exclusion` and so on), and `app/extraction.py` groups that list into the response shape. One clause type keeps the schema small: a nested schema with a separate object type per field was rejected by the API as "compiled grammar too large". Fields not stated in the document come back as `null` or `[]`, and the prompt forbids guessing.
4. **Source check.** Every `source_clause` is looked up in the extracted text (`app/provenance.py`), ignoring case, spacing and curly quotes. Each item gets a `provenance_check`:
   - `verified`: found on the stated page.
   - `page_corrected`: found on a different page, and `page` is fixed.
   - `not_found`: not in the document. The item is flagged and listed in `warnings`.
5. **Comparison.** Both PDFs are analysed in parallel. A third call gets both full texts and both extractions, and lists only changes that affect cover, cost or obligations. Changes are sorted High to Low, and their old and new quotes are checked against the right document.
6. **Saving.** Each analysis becomes one `policy_analyses` row with `verified = false` (a person verifies it later). `extracted` holds one key per item, each with `value`, `source_clause` and `page`, as the database's `has_value_provenance` check requires. Sub-limits use `sub_limit_*` keys, which the `/policies/[id]` page shows. A row needs a policy, so if no `policy_id` is given and the policy number isn't in the register, the response says it wasn't saved and why. The comparison itself is returned, not stored.

**Refusal fallback:** requests opt in to the API's server-side fallback (`fallbacks="default"`), so if the model declines for policy reasons the API retries on its default fallback model in the same call. The `model` in the response says which model answered.

## Errors

Every error has the same shape: `{"error": {"code": "...", "message": "..."}}`.

| Status | Codes |
| --- | --- |
| 400 | `file_missing`, `file_empty`, `same_file` |
| 413 | `file_too_large`, `too_many_pages` |
| 415 | `unsupported_file_type` |
| 422 | `pdf_unreadable`, `pdf_encrypted`, `pdf_no_text`, `ai_refused`, `invalid_request` |
| 429 | `ai_rate_limited` (with `Retry-After`) |
| 502 | `ai_request_rejected`, `ai_output_truncated`, `ai_bad_output` |
| 503 / 504 | `ai_not_configured`, `ai_unavailable` / `ai_timeout` |

## Live check (December 2026)

Run against the sample PDFs and checked against the answer key in [`samples/README.md`](../../samples/README.md):

- `/analyse-policy` on the 2024-25 wording returned every key value correctly (sum insured, deductible, earthquake sub-limit, 30-day notification, all 12 exclusions, 5 warranties and the conditions). All 47 quotes were verified on their pages.
- `/compare-policies` on the 2025-26 base and Option B returned exactly 4 changes: the deductible and the notification period as narrower, and the two parts of the fire and explosion exclusion as broader. It reported no administrative changes, and all quotes were verified.
- Each analysis took about 85-105 seconds at effort `high`, using about 6,800 input and 9,300-9,800 output tokens. The four calls cost about US$0.79.
- At `AI_API_EFFORT=medium` the results were identical: the same values, all quotes verified, and the same 4 changes and ratings. It saved only about 4% in cost (US$0.76) and about 10% in time on the single analysis. Most of the output is the extracted JSON itself (one verbatim quote per item), not thinking, so effort has little to cut. The default stays `high`, which leaves headroom for longer and messier real wordings.

## Cost

Each `/analyse-policy` call is one Claude request: the whole document in, the JSON out, plus thinking. `/compare-policies` makes three calls (two analyses, one comparison). The response's `usage` field reports the tokens each call used.
