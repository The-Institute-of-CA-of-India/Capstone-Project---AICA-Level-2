# Implementation plan — release 1 (core books)

Ordered milestones. Each ends with a check that must pass before the next starts. Nothing is marked
done without evidence in the handoff.

## M0 — Baseline (DONE, 2026-12-05)

- Domain core: integer paise, quantities, GST maths, Indian formatting, lossless allocation.
- Voucher validation: balance, period, references, both-sides guard, positive quantities.
- Reports: Trial Balance, Balance Sheet, P&L, Day Book, Ledger statement, Stock Summary
  (moving average), GST split.
- Evidence: `npm test` → 16 passed; `npm run typecheck` → clean; `precheck --final` → see log.

## M1 — Persistence and company lifecycle (DONE, 2026-12-05)

1. `packages/store`: SQLite schema + migrations + transaction helper + audit log writer.
2. Company create/open/close; company folder layout; data-root setting; `Main Location` godown auto-created.
3. Predefined group tree (28 groups) seeded with correct natures and parents.
4. Repository functions for groups, ledgers, stock items, godowns.
   **Acceptance met:** a company created on disk reopens with its masters; 30 audit rows exist right
   after creation (company + 28 groups + godown); a duplicate ledger name is rejected as
   `ledger.duplicate`; UPDATE/DELETE on `audit_log` are refused by SQLite triggers.
   **Evidence:** `npm test` → 33 passed (core 16, store 17); `npm run typecheck` → clean. Schema guards
   are exercised directly: `integrity_check` = ok, `foreign_key_check` empty, FK and integer CHECK
   violations abort, a second `company` row is refused, and a newer `user_version` refuses to open.

## M2 — Vouchers (DONE, 2026-12-05)

5. Voucher types with numbering sequences per FY; prefix/suffix.
6. Posting service: validate → transaction → sequences → audit. Single path for all types.
7. Sales, Purchase (with stock and GST lines), Payment, Receipt, Contra, Journal, Credit/Debit Note,
   Stock Journal.
8. Alter and reverse (no hard delete).
   **Acceptance met:** all nine types post through one path; unbalanced input is rejected before
   write (and the sequence stays untouched); altering leaves the old revision as SUPERSEDED with an
   `alter` audit row carrying before/after; a reversal restores ledger balances exactly and flips
   stock movements; posted rows reject UPDATE/DELETE and illegal status transitions at the SQLite
   level.
   **Evidence:** `npm test` → 45 passed (core 16, store 29); `npm run typecheck` → clean.

## M3 — Reports wired to the store (DONE, 2026-12-05)

9. Trial Balance, Balance Sheet, P&L, Day Book, Ledger and Stock Summary each have one typed entry
   point on the company handle (`reports.*`), reading live postings; the action registry wraps them
   in M5.
10. Drill ids travel in the rows (`ledgerId`, `voucherId`); `vouchers.get(id)` resolves a Day Book or
    ledger row to its voucher. The UI drill-through arrives with M5.
11. Period selection: a validated `DateRange` per report plus `reports.fiscalYearPeriod()` as the FY
    default; Balance Sheet and Stock Summary validate their `asOf` date. Indian formatting already
    exists in core (`formatIndian`) and is applied by the UI in M5.
    **Acceptance met:** a scripted April–May book gives a TB that ties, a balance sheet that tallies
    as of both dates, P&L that changes with the period, and stock values hand-checked against moving
    average (110000 → 82500 paise). Altered vouchers appear once (latest revision); a reversal and
    its original net to zero in the reports.
    **Evidence:** `npm test` → 53 passed (core 16, store 37); `npm run typecheck` → clean.

## M4 — Tally XML import (read-only first) — IN PROGRESS (2026-12-05)

12. DONE — `packages/tally-xml`: limited envelope parser with UTF-8/UTF-16 BOM decoding and typed
    errors. Limits: 16 MiB, depth 64, 200,000 elements, 64 attributes per element, 1,000,000
    characters per text node; DOCTYPE/ENTITY refused.
13. NOT STARTED — write masters (ledgers, groups, stock items) and vouchers into a company. Needs a
    real `Export Data` file; the inspected file is an **Import Data** envelope with one Payment
    voucher and no masters. **BLOCKED** on that file; no guessed mapping is shipped.
13a. DONE — parser trust boundary measured: `test/fuzz.test.ts` (400 deterministic mutations, every
    truncation, hard-limit overrides) proves every input parses or throws a `TallyXmlError`;
    `test/performance.test.ts` parses a 200,000-element file at the element limit in ~0.2 s total
    suite time and rejects 200,001 elements immediately. Both run in `npm test`.
13b. DONE — read-only reconcile (`tally.reconcile`, DEC-012): compares a parsed export against the
    open company by voucher type+number+date (option `number-date`), reports matches, amount
    differences, missing vouchers/masters, rejected vouchers and company-only vouchers. Reuses store
    read methods only; six tests.
13c. DONE — CLI batch preview: several files or a directory, aggregate totals, per-file errors that
    do not abort the batch, and cross-file duplicate vouchers by `type|number|date`. Single-file
    output unchanged. Eight CLI tests.
13d. DONE — error catalogue in `docs/API_SPECIFICATION.md`: every `xml.*`, `file.*` and `tally.*`
    code with severity, cause and fix, plus troubleshooting order.
14. DONE — read-only dry run (`previewTallyExport`, `previewTallyExportFile`): per-entity
    ready/rejected, voucher totals and balance, duplicate detection, undeclared-ledger warnings,
    unsupported tags, and inventory lines counted but not imported. Masters are checked by identity
    only (name, duplicates); parent, opening balance, unit and GST rate are not interpreted until a
    real masters export shows their shape.
    **Acceptance (partial):** a malformed or oversized file is rejected with one typed error and no
    store access; the real Tally envelope parses into a balanced ₹44.00 Payment preview with both
    ledger lines. **Still required** before full acceptance: a masters+vouchers export so that
    "imported masters appear with correct opening balances" can be met by item 13.
    **Evidence:** `npm test` → 79 passed (core 16, store 37, tally-xml 26); `npm run typecheck` →
    clean.
    **Dependency:** item 13 needs a Tally `Export Data` XML containing masters and vouchers.

## M5 — Desktop shell and UI parity — IN PROGRESS (2026-12-05)

15. DONE — typed action registry + Electron shell in `apps/desktop`: 28 actions (company lifecycle,
    masters, vouchers post/alter/reverse/list/get, six reports + fiscal year, audit trail, Tally
    preview and reconcile) behind one `invoke(name, input)` boundary. Inputs are validated at the boundary
    (`action.input` with a field), store errors pass through with their stable codes, unknown errors
    rethrow, and every invoke carries one `traceId` into the store audit rows.
    Electron main (`src/main.ts`) exposes only `invoke`/`list` over IPC; the window is sandboxed
    (`contextIsolation`, no node integration), navigation and new windows are blocked, and the
    renderer runs under a strict CSP.
    **Evidence:** `apps/desktop/test/registry.test.ts` (journey + guards + trace propagation);
    `npm run desktop:smoke` → `SMOKE_OK groups=28`, `WINDOW_READY actions=28`, exit 0;
    `npm run desktop:screenshot` → renders the shell into `Target/screenshots/shell.png`
    (1280×852 capped, exit 0) from a temp data root, so no company data reaches the image.
16. PARTIAL — Tally-style shell (`apps/desktop/renderer`) against the user's textual UI directive
    (palette in `docs/UI_SPECIFICATION.md`): 4-zone chrome (navy navbar, sky-blue context bar, 132 px
    key rail, bottom shortcut bar), zero radius, Gateway of Tally split view with company table and
    keyboard-cursor menu, plus registry-backed screens for Chart of Accounts (groups/ledgers), Day
    Book, Trial Balance, Balance Sheet, Profit & Loss, and Stock Summary. Keys: Alt+F (find), K/F3/
    Alt+C/Alt+F3 (company menu), C (create), A (accept), F1 (help), arrows/Enter (Gateway menu),
    Q (quit), Esc (back). Matchers are unit-tested (`test/keys.test.ts`) and the live journey asserts
    Alt+F focus plus both company-menu shortcuts; F12 is shown in the footer but has no panel yet
    (documented gap, not parity). Alt+F12/filter is deliberately unregistered because no filter UI
    exists.
    Voucher entry, master edit, import/export/share/print and Ratio Analysis/Dashboard are visibly
    disabled with a reason.
    **UI journey check:** `npm run desktop:journey` builds the separate harness entry
    (`src/journey-main.ts` → `apps/desktop/harness/journey-main.cjs`, gitignored; DEC-013) and
    seeds a temp company with two ledgers, one stock item (10 NOS @ ₹60) and one ₹44 payment through
    the registry, boots the real renderer, and asserts seven screens from rendered text: Gateway
    (company, period, last entry), Chart of Accounts (28 groups, both ledgers), Day Book (type, amount,
    narration), Balance Sheet (assets −44.00, liabilities 0.00, P&L −44.00, difference 0.00), Profit &
    Loss (income 0.00, expenses 44.00, net −44.00), Stock Summary (Pen, 10 NOS, 600.00) and Trial
    Balance (Cash/Rent rows, difference 0.00, reached through Display More Reports). Each screen also
    saves a 1280×852 PNG under `Target/screenshots/`. Last run: `JOURNEY_OK screens=…` (7 screens),
    exit 0, all screenshots visually inspected.
    **Deviations:** own wordmark/icon (no Tally assets), company search instead of global find,
    native Windows frame instead of drawn window buttons.
    **Evidence:** `npm test` → 116 passed (15 files) after M4 reconcile/fuzz/perf/CLI batch and key
    tests; `npm run desktop:smoke` → `SMOKE_OK groups=28`, `WINDOW_READY actions=28`; journey →
    `JOURNEY_OK screens=…` (7 screens), exit 0, temp data root removed. The build fails if the
    production bundle contains journey seed code; `--journey` on the production entry errors with a
    pointer to the harness script.
17. NOT STARTED — pixel comparison against captured screenshots at matching viewport sizes.
    **Acceptance:** a full journey (create company → masters → sales voucher → drill to ledger) runs
    with the keyboard only, and screens are compared side by side with the target.
    **Dependency:** screenshots from the running target (see `docs/UI_SPECIFICATION.md`).

## M6 — Packaging and handover

18. `run.bat` launcher (preset kit) with run/trace/test/diagnose; first-run data root.
19. Windows installer artifact, versioned; no secrets, no company data in the package.
20. Docs: user guide for release-1 scope; explicit limitations list.

## Deliberately deferred (inventoried, not implemented)

Payroll, banking automation, cost centres, budgets, multi-currency, price lists/batches, GST return
preparation, e-invoice/e-way bill, audit-trail reports beyond the log, multi-user/sync, TDL. The tier
mapping and offline alternatives for online-only features are in `docs/TALLY_TIERS.md`; the evidence
still needed from the target is listed as prompts in `docs/RESEARCH_PROMPTS.md`.

## Risks

| Risk | Mitigation |
|---|---|
| No live target observation yet | M4/M5 are gated on captured exports and screenshots; nothing pretends parity before that |
| Scope creep from "everything" | release-1 list is fixed in `docs/PARITY_CHECKLIST.md`; additions need a decision entry |
| Money bugs | integer paise + invariant tests at every report seam |
| SQLite availability in Electron | M1 uses Node's built-in `node:sqlite` (DEC-007), so there is no native module to rebuild; verify the packaged Electron runtime exposes it at M5 |

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
