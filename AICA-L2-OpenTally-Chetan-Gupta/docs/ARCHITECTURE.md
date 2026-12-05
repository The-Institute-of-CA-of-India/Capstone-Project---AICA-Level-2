# Architecture — OpenTally

Decided stack (DEC-001): **Electron + React + TypeScript, SQLite, typed action registry over IPC.**
Licence: proprietary, all rights reserved (DEC-016). Release-1 scope: core books (company + masters + 8 accounting voucher types + Stock
Journal, six reports, Tally XML import).

## Layers, one direction only

```
apps/desktop/renderer (React)      UI, keyboard map, themes — no SQL, no domain logic
        │  typed action calls (invoke)
apps/desktop/main (Electron)       window, typed action registry, IPC validation, tracing
        │
packages/tally-xml                 import/export client + isolated, limited parser
packages/store                     SQLite persistence, migrations, company folders, masters, append-only audit log
packages/core                      money, masters, vouchers, validation, invariants, report computation
```

Rules:
- **One typed action registry** (THR-47). Every user capability is a named action with an input
  schema and a result schema; the renderer may call nothing else. Headless CLI and any future MCP
  server call the same registry, so "every feature also works without the GUI" stays true.
- **The renderer never touches the database.** It renders what an action returned.
- **Reports read postings, never caches.** A stale cached figure is a correctness bug (constitution).
- **Trust boundaries**: imported XML/CSV, the company folder, and any socket are untrusted — parsed
  with size and depth limits, validated by content before use. Tally's gateway is an outbound
  integration target we talk to, not an input we trust.

## Why Electron and not a browser app

TallyPrime is a dense, keyboard-driven desktop app: F2/F3/F11/F12 keys, drill-down on Enter,
modal sub-screens, fast list navigation. An Electron shell gives a real window, global shortcuts,
local file access for company folders, and Playwright for pixel comparison — while keeping the
whole product in one language.

## Company storage

One company = one folder containing one SQLite database, mirroring Tally's copy-a-folder backup
model. Implemented in M1 as:

```
<data root>/<company-slug>/
  company.db            company row, groups, ledgers, stock items, godowns, audit log
  company.db-wal/-shm   SQLite WAL sidecars while the company is open
```

No separate JSON sidecar: the `company` table is the metadata (FY, books begin, GSTIN, currency),
so the database cannot disagree with a file next to it. SQLite runs in WAL mode with foreign keys on,
one writer, and a transaction per create. Backup = folder copy while the app is closed (or
`VACUUM INTO` for a hot copy). Migrations are `packages/store/migrations/NNNN_*.sql`, with
`PRAGMA user_version` as the schema marker.

## Posting pipeline (single path for every voucher type)

1. UI form collects a draft voucher and calls `voucher.validate`.
2. `packages/core` returns typed issues; the form shows them at the field that caused them.
3. `voucher.post` re-validates server-side (never trust the renderer), then in one transaction:
   writes header + entries + stock movements + audit row, updates sequences.
4. Any invariant failure rolls the whole transaction back and returns one message.
5. Reports are recomputed on demand from postings.

## Tracing (P9)

A trace id is minted at every entry point (app start, action invocation, XML import) and flows
through store and report calls: fields `traceId`, `action`, `file`, `function`, `line`, `durationMs`,
`status`. Logs never contain company financial data beyond ids and totals.

## Non-goals for release 1

TDL interpretation (DEC-004), TallyPrime Server/multi-user sync, e-invoicing, payroll, banking
automation. Each is inventoried in `docs/FEATURE_INVENTORY.md` and shown in the UI as unavailable
rather than faked.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
