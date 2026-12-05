# Security review and test run (5 Dec 2026)

Scope: the whole repo — `apps/web`, `services/ai-api`, `services/mcp-server`, `db`, `n8n`.

## Findings

| Check | Result | Action |
| --- | --- | --- |
| **Committed secrets** | None. No secret pattern in any commit (Anthropic, Supabase, JWT, Postgres URL, AWS, GitHub, Slack keys, private keys). The real `.env` values were also searched for directly in the full history: not found. `.env` and `.env.*` are git-ignored; the `.env.example` files hold names only. | None needed. |
| **service_role key in browser code** | None. It is read only in files marked `server-only` / `use server`, or in server pages and route handlers. No `"use client"` file imports them. The browser uses the anon key, which RLS gives no access. The built browser bundle contains no key. | None needed. |
| **Input validation** | Server actions, the claims export, the assistant route, the AI API, the MCP tools and the n8n Code nodes all validate their input. The policy page already returns 404 for a non-UUID id. | Defence in depth: claim ids are checked as UUIDs before they go into the PostgREST `or()` filter string on the policy page. |
| **Unsafe SQL string building** | None. n8n SQL uses `$1…` parameters; the web app, AI API, MCP server and seed script use the Supabase client. | None needed. |
| **Upload size/type checks** | The AI API checks the extension, content type, `%PDF` signature, 10 MB per file and the page count. But the multipart body was fully received and written to a temporary file *before* those checks ran, so a huge request was still accepted onto disk. | **Fixed:** `BodySizeLimit` middleware refuses a body over 21 MB (two PDFs plus form fields) with 413. It checks `Content-Length` up front and counts chunked bodies as they arrive. |
| **Overly open CORS** | The AI API allowed any request header (`allow_headers=["*"]`), and `AI_API_CORS_ORIGINS` would accept `*`. More importantly, CORS does not stop a page on another site from *sending* a form POST: any site could make the browser upload a PDF, spend Claude credits and write to `policy_analyses`. `/api/assistant` would likewise accept a cross-site `text/plain` POST. | **Fixed:** the AI API allows only the `Content-Type` header and no credentials. The origins setting refuses `*` and malformed values. `OriginGuard` refuses any POST whose `Origin` header is not allowed (403); requests with no `Origin`, such as n8n and curl, still work. `/api/assistant` accepts only same-site `application/json` requests (403 / 415). Server actions keep Next.js's built-in origin check. |
| **Bug found while writing tests** | `db/seed.py` `add_year(date(2024, 2, 29))` crashed: there is no 29 Feb 2025. | **Fixed:** a term starting on 29 Feb ends on 28 Feb. |

## Tests added

| Area | Where | Covers |
| --- | --- | --- |
| Financial year at 31 March / 1 April | `db/tests/test_seed_helpers.py`, `services/mcp-server/tests/test_helpers.py`, `apps/web/tests/fy.test.ts` | 31 Mar 2025 → FY2024-25, 1 Apr 2025 → FY2025-26 (and 2026); January; century wrap; timestamps read in IST (31 Mar 19:00 UTC = 1 Apr IST); label parsing. |
| Loss ratio | `db/tests` (seed data, FY2021-22 = 83.9%), `mcp-server/tests/test_helpers.py`, `apps/web/tests/loss-ratio.test.ts` | incurred = paid + max(reserve − paid, 0); split by FY of loss at the 31 Mar / 1 Apr boundary; every status counts, only the selected classes; losses after the as-at date and FYs without premium are left out. |
| Renewal RAG thresholds | `mcp-server/tests/test_helpers.py`, `apps/web/tests/renewal-rag.test.ts` | −1 lapsed; 0 and 30 red; 31 and 60 amber; 61 and 90 yellow; 91 green; dashboard bands (≤30 red, ≤60 amber). |
| Notification deadline | `apps/web/tests/notification-deadline.test.ts` | The n8n *Build draft claim* node run as n8n runs it: date of loss + days across a month end, the FY boundary, a year end and leap and non-leap February; the Config default; no date of loss; days left, URGENT and OVERDUE. Also the /claims draft list's days left and urgency bands. |
| Security fixes | `services/ai-api/tests/test_security.py` | Cross-site POST refused before any work; the web app's origin and no-Origin requests allowed; GET not blocked; preflight allows only `Content-Type`; origin setting refuses wildcards; oversized and chunked bodies refused; bad `Content-Length`. |
| Seed helpers | `db/tests/test_seed_helpers.py` | `add_year` (including the leap-day fix); every claim in the FY of its loss; notification days for every policy; repeatable build. |

## Results

| Suite | Command | Result |
| --- | --- | --- |
| AI API | `cd services/ai-api; .\.venv\Scripts\python.exe -m pytest -q` | **47 passed** |
| MCP server | `cd services/mcp-server; .\.venv\Scripts\python.exe -m pytest -q` | **82 passed** |
| Seed helpers | `services\mcp-server\.venv\Scripts\python.exe -m pytest db/tests -q` (from the repo root) | **17 passed** |
| Web helpers | `cd apps/web; npm.cmd test` (vitest) | **32 passed** |
| Web type-check, lint, build | `npx tsc --noEmit`, `npm.cmd run lint`, `npm.cmd run build` | clean; no keys in the browser bundle |

Live checks against the running services, chosen so that none of them calls Claude:
- AI API: cross-site POST → 403; the web app's origin and no Origin → handled; 50 MB body → 413; preflight with an extra header → refused; GET `/health` from any site → 200.
- `/api/assistant`: cross-site POST → 403; `text/plain` → 415; same-site JSON → validated normally.

## Not covered

- Supabase RLS policies were not re-tested live in this review (they were tested in PGlite when the schema was built).
- The n8n instance's own credential store and the Supabase project settings (for example "Enforce SSL") are outside the repo.
