# Parity checklist — release 1

"Release 1 done" means every row in **Scope** is IMPLEMENTED+TESTED, and every deferred row is
visibly unavailable in the UI with a reason. Status values follow `docs/FEATURE_INVENTORY.md`.
**No row is VERIFIED against TallyPrime**: the target was never exercised in this environment, so
every "TESTED" below means our own tests/journey, and the tier matrix in `docs/TALLY_TIERS.md`
records what is not built.

## Gate 0 — Non-negotiable invariants (must never regress)

| # | Check | Status |
|---|---|---|
| G0.1 | Every posted voucher balances to the paisa | IMPLEMENTED, TESTED (core + store) |
| G0.2 | Balance Sheet difference is 0 after any sequence of vouchers | IMPLEMENTED, TESTED (core + store) |
| G0.3 | Trial Balance debit total equals credit total | IMPLEMENTED, TESTED (core + store) |
| G0.4 | No floating-point money anywhere | IMPLEMENTED, TESTED (integer paise across core/store/desktop) |
| G0.5 | Posted vouchers are append-only; altering writes an audit row | IMPLEMENTED, TESTED (SQLite UPDATE/DELETE triggers + alter/reverse tests) |
| G0.6 | No company data, GSTIN or secret in logs or commits | POLICY, NOT VERIFIED repo-wide (tests use fictional names; logs print paths/codes, not contents) |
| G0.7 | XML trust boundary cannot bypass limits, hang, or throw uncaught | IMPLEMENTED, TESTED (fuzz: 400 mutations + every truncation; 200k-element performance and fail-fast) |

## Scope — release 1

| ID | Feature | Status |
|---|---|---|
| A1 | Create company (name, FY, books begin, GSTIN, state) | PARTIAL — these fields exist and are tested; mailing/contact/currency/vault absent |
| A2 | Company list / open / close, data folder | PARTIAL — list/open/close/current + menu; no alter/folder picker |
| B1 | Predefined group tree (28, correct natures) | IMPLEMENTED, TESTED |
| B2 | Ledger create/alter/display with opening balance | PARTIAL — create/display + opening balance; no alter |
| B6 | Stock item create with unit, GST rate, HSN, opening | PARTIAL — implemented for simple units; no groups/categories/alternate units |
| B7 | Godown (Main Location auto-created) | IMPLEMENTED, TESTED (create/list, auto Main Location) |
| C1 | Sales, Purchase, Payment, Receipt, Contra, Journal, Credit Note, Debit Note | IMPLEMENTED, TESTED (+ Stock Journal) |
| C2 | Stock Journal | IMPLEMENTED, TESTED (ledger side; godown movement limited) |
| C5 | Narration; item-mode and accounting-mode entry | PARTIAL — narration + accounting mode; no item mode |
| C10 | Voucher numbering per type per FY | IMPLEMENTED, TESTED |
| C11 | Alter + reverse with audit trail | IMPLEMENTED, TESTED |
| D1 | Balance Sheet, P&L, Trial Balance, Day Book, Ledger, Stock Summary | IMPLEMENTED, TESTED (+ UI journey on all six) |
| F2 | Tally XML import, dry run first | PARTIAL — bounded read-only parser, preview, batch preview and reconcile implemented and tested; **write path BLOCKED** on a real masters+vouchers export |
| E2 | Keyboard map verified key by key | PARTIAL — implemented keys are unit-tested and journey-asserted in our build; not compared with the target |
| E5 | Validation/error presentation matches target | PARTIAL — typed inline errors; no target comparison |
| N1 | Multi-file/directory preview with cross-file duplicate detection | IMPLEMENTED, TESTED (CLI batch JSON/text, per-file errors, aggregates) |
| N2 | Read-only reconcile against an open company | IMPLEMENTED, TESTED (identity type+number+date default; amount differences; company-only; rejected) |
| N3 | Error-code catalogue shared by CLI/UI/docs | IMPLEMENTED — `docs/API_SPECIFICATION.md` covers every `xml.*`/`file.*`/`tally.*` code |

## Deferred with an explicit reason (release 2+)

Payroll (B12, C4, D7) · GST returns (D8) · banking automation (C9) · cost centres (B3, D4) ·
bill-wise interest and credit limits (D2 remainder) ·
budgets (B4, D5) · multi-currency (B5, C8) · price lists/batches (B10, B11) · TDS/TCS (C7) ·
job work (C2 partial) · audit-trail reports (D9) · multi-user/sync (F8) · TDL (F4) ·
e-invoice/e-way bill (F9) · printing layouts beyond a plain invoice (H1/H2) · online features listed
in `docs/TALLY_TIERS.md` (connected GST/banking, TallyDrive, remote access, WhatsApp) with their
offline alternatives.

Each must appear in the app as "not available in this version — see docs/PARITY_CHECKLIST.md".
Saying nothing is not an option. F12/Configure is currently shown in the footer without a panel:
that is a known gap, not parity.

## Evidence required before any row becomes VERIFIED

1. The behaviour was exercised in our build.
2. An automated test covers the seam (`npm test`).
3. For UI rows: a screenshot comparison recorded in `docs/UI_SPECIFICATION.md`.
4. For imported data rows: a reconciliation against the Tally export that produced it.

Release-1 evidence now available: `npm test` (15 files, 116 tests), `npm run typecheck`, `npm run desktop:smoke`
(`SMOKE_OK groups=28`, `WINDOW_READY actions=28`), `npm run desktop:screenshot`, and
`npm run desktop:journey` (7 screens + Alt+F/Alt+C/Alt+F3 asserted; screenshots under
`Target/screenshots/`). The journey harness is built separately to `apps/desktop/harness/`; the
production bundle contains no journey code (build guard).

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
