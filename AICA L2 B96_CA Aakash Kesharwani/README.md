# CA Talk — demo prototype

AI-powered vernacular knowledge network and pay-per-minute micro-consultancy **prototype** for CAs, MBAs and finance experts in India.
**Demo only:** fictional experts, simulated wallet ("Demo money"), no real calls, no real ICAI verification, no payment gateway.

## Stack
TanStack Start (React 19 + TypeScript + Vite), Tailwind CSS v4, Lucide icons, Zod. App state/auth use `localStorage` (prototype only), so the UI renders client-side.
AI runs on server routes: `src/routes/api.*.ts` → `src/server/ai.server.ts` (`gemini-router`, `gemini-polish`, `gemini-summary`, `sarvam-triage`).

## Secrets (server-side only)
Add in Lovable → Secrets: `GEMINI_API_KEY`, `SARVAM_API_KEY`. Never in client code, `VITE_*` or `localStorage`.
Gemini model: one constant in `src/config.ts` (mirrored in `src/server/ai.server.ts`).
No keys, or any failure / 15 s timeout → every AI feature falls back to a built-in **Demo AI** and shows a "Demo AI" chip.

## Structure
`src/routes/` (file routes; `_app.tsx` = layout + auth guard) · `src/views/` (screens) · `src/components/` · `src/lib/` (`ai.ts`, `storage.ts`, `billing.ts`, `matching.ts`) · `src/data/seed.ts` · `src/types.ts` · `src/config.ts`.

## Demo walkthrough
Quick Demo Login → **Demo Client** (₹500, Raipur, Hindi) → tap the Chhattisgarhi sample → **Consult Now** → Pre-Call AI Brief (or skip) → Start Call (30× demo speed) → End Call → AI summary + receipt. Then log in as **Demo CA**.

## Ethics & honesty
Knowledge-sharing only (ICAI Code of Ethics): no rankings, ratings or fee/outcome claims. AI outputs carry "AI-generated, for guidance only — not a professional opinion." External-expert search only builds a Google query and a draft note — no scraping, no automation.

## To go to production
Real authentication, real payments + GST invoicing, ICAI membership verification, a database with RLS, call infrastructure, DPDP compliance, legal review.
