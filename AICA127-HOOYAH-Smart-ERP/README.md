# HOOYAH Smart ERP — ICAI AICA Level 2, Batch 127

AI-enabled inventory control and accounting automation for rural manufacturing enterprises.

**Educational capstone submission — restricted demonstration scope.** This is a sanitized derivative of the original V9.1 web application, with actual backend reference exports. The live service and actual business data are excluded. The participant is responsible for publication rights and the ICAI declaration. No production use.

## Business problem
A small socks manufacturing unit in rural Wayanad relies on periodic stock counts and outside accounting support. The prototype aims to empower non-accounting employees to capture routine documents, improve book-stock visibility and retain human authorization and professional oversight. Physical stock verification remains necessary.

## Architecture and learning
React/TypeScript frontend developed with Google AI Studio and ChatGPT -> Supabase authentication -> authenticated Gemini Edge Function -> structured invoice draft -> human review -> deterministic purchase RPC -> inventory WAC, double-entry journal and MIS. Day 1 prompting and governance, Day 2 computer vision, Day 4 full-stack development and Supabase, Day 5 workflow automation concepts. Day 3 programming concepts informed the approach; Day 4 Android development was applied using Manus AI and Capacitor. A private debug APK was compiled; physical APK testing remains unconfirmed. Python and n8n/MCP are not deployed. ChatGPT assisted requirements, prompts, code, debugging and documentation; participant supplied professional requirements and performed verification.

## Folder guide
- `web/`: sanitized active V9.1 source, dependency manifests and legacy endpoint retired with HTTP 410. Real brand artwork replaced with neutral artwork; live URL and fixed supplier identifier removed.
- `backend/`: actual exported database function definitions and structural metadata, plus the reformatted Gemini Edge Function. Read the backend README first.
- `prompts/`: archived early Android build/test prompts and actual deployed invoice extraction prompt.
- `examples/`: fictional invoice text/image and observed before/after balance results.
- `evidence/`: test summary and limitations.

## How to review or run
Inspect the source and test evidence. For the frontend, install dependencies in `web/` using a compatible Node/Bun version and the supplied manifest/lock; run `npm run dev` or `bun run dev`. A complete dependency install/build and runtime regression have not been performed on this derivative. Do not connect to the original database. A separate Supabase test project requires a properly ordered migration built from the reference exports, reviewed ACLs/RLS, synthetic opening balances and account masters, an authenticated OWNER profile, and deployed `scan-invoice` function with server-side `GEMINI_API_KEY`. Enter only a project publishable key in client settings. No ready-to-run database migration or seed is supplied, and clean restoration has not been verified.

## Demonstrated workflow (original application)
One approved simulated credit purchase: 100 kg x INR 360 = 36,000, illustrative IGST 1,800, total 37,800. Dr raw materials 36,000; Dr simulated recoverable GST 1,800; Cr supplier payable 37,800. Black yarn stock 30 -> 130 kg, WAC 265 -> 338.0769, value 43,950. Net trial balance 4,483,850 each side. Live re-scan on 28 Nov 2026 succeeded without posting; the invoice and opening dates are simulated future dates. The sample is not valid for actual GST/payment. Do not repost into the original database.

## Scope and limitations
Single preverified synthetic invoice posting in the web interface; other invoices extraction-only. General receipt verification, production lifecycle, sales, payroll, statutory GST, full costing, physical APK operation and production security remain outside demonstrated scope. The database includes scaffolding and routines for additional operations, not proof of complete modules. See test summary and backend README. Human review is required and AI output may be wrong. The educational source derivative has not been redeployed. This educational submission excludes the live service and actual business records.

## Android and final presentation update — 29 November 2026
- `android/`: sanitized Android educational source ZIP and original build report with public-derivative caveats. Rebuild and runtime tests pending. Original debug APK excluded.
- `prompts/04_manus_android_prompt.md`: summarized Android development prompts.
- `evidence/android_test_results.md`: build outcomes and limitations.
- `presentation/`: final presentation and updated project report.
Desktop and Android browser access reported working; iPhone login not confirmed. No formal ICAI submission or production deployment is asserted.
