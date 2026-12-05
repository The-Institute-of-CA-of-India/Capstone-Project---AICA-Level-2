# TallyPrime tiers → OpenTally scope and offline alternatives

Source: `TallyPrime features by tier.docx` (research dated 5 Dec 2026, latest release TallyPrime 7.2).
That document is third-party research, not Tally's contract; menu paths and Educational-mode details
are explicitly unconfirmed there. This file maps it to **our** build and records, honestly, what is
implemented and what an offline alternative would be.

Statuses follow `docs/FEATURE_INVENTORY.md`. **No tier-specific feature is implemented yet**; the
existing base (company, masters, 9 voucher types, reports, audit log, Tally XML preview/reconcile)
covers parts of Tier 1 only. "Alternative" below is a design commitment, not a shipped feature.

## How Tally's tiers actually map

Tally has no paid "Edu" product above Free. The researched mapping:

| Tier | In Tally | Includes |
|---|---|---|
| Free | Educational mode (no licence) + 7-day trial | Core software with date limits, no connected services |
| Edu | Licensed Silver or Gold + TSS subscription | Free + Tier 2 |
| Enterprise | TallyPrime Server on a Gold licence | Edu + Tier 3 |

## Tier 1 — Free / Educational (offline core)

| Feature | OpenTally | Offline alternative / note |
|---|---|---|
| Voucher/report dates limited to 1st, 2nd, 31st | Not applicable | OpenTally has no licence/date restriction; any valid date in the FY is accepted. This is a deliberate difference, not parity. |
| Chart of accounts (groups + ledgers) | PARTIAL — 28 groups, ledger create/list | Full ledger fields (bill-wise, bank, GST, TDS, credit limits) still to build. |
| Vouchers and Day Book | IMPLEMENTED — 9 types + Day Book | — |
| Bill-wise tracking | NOT STARTED | Same tables as bill-wise would need: bill references and allocation. Offline by nature. |
| Cost centres and categories | NOT STARTED | Offline by nature. |
| Interest calculation | NOT STARTED | Offline by nature. |
| Multi-currency | NOT STARTED | Offline by nature (rates entered manually). |
| Multiple companies and consolidation | PARTIAL — multiple companies, no consolidation | Consolidation can be computed offline from company DBs. |
| Voucher controls (post-dated, numbering series, user-defined types) | PARTIAL — auto numbering per type/FY; no post-dated/series/types | Offline by nature. |
| Budgets | NOT STARTED | Offline by nature. |
| GST invoices (tax invoice, bill of supply) | NOT STARTED | Invoice layout/print is ours to design; no Tally assets. |
| Orders, GRN, delivery notes | NOT STARTED | Offline by nature. |
| Price lists and discounts | NOT STARTED | Offline by nature. |
| GST reports/data from books | NOT STARTED (only tax split in core) | Offline computation from own postings; filing itself needs the portal (see Tier 2). |
| Stock groups, godowns, batches, reorder, BoM, manufacturing/job work, inventory reports | PARTIAL — items, godowns, Stock Journal, Stock Summary; no groups/batches/BoM/job work/ageing | Offline by nature. |
| Cheque printing, cheque books, PDC | NOT STARTED | Printing can be local/layout-driven. |
| Bank reconciliation (auto BRS), payment advice, deposit slips | NOT STARTED | Offline alternative: import bank statement CSV/MT940 and match locally. |
| Payroll and payslips | NOT STARTED | Offline by nature (print/PDF locally). |
| Financial/management reports (payment performance, item profitability, cash/funds flow) | NOT STARTED | Offline computation from postings. |
| Edit Log | PARTIAL — append-only audit_log; no report/UI | Offline: query the log and render a report. |
| User controls and TallyVault (company password) | NOT STARTED | Offline alternative: OS file permissions + optional SQLCipher-style encryption is a design decision, not yet made. |
| Backup and restore | NOT STARTED | Offline: copy the company SQLite file safely (VACUUM INTO / file copy while closed) — not yet a command. |
| Password policy and TallyAudit | NOT STARTED | Ties to the user model above. |
| Languages | NOT STARTED | Offline: UI string catalogue; no Tally dictionaries copied. |
| 7-day trial | Not applicable | OpenTally has no trial gate. |

## Tier 2 — Silver/Gold + TSS (licence + connected services)

| Feature | OpenTally | Offline alternative |
|---|---|---|
| Any voucher date | Already unrestricted | — |
| Multi-user on one LAN (Gold) | NOT STARTED — single-user SQLite | Documented limitation: one writer at a time. A future local server could serialise writes; do not claim concurrency before it exists. |
| Licence server internet check | Not applicable | No licence. |
| Free upgrades | Not applicable | Source + releases. |
| Connected e-invoice / e-way bill | NOT STARTED | Generate the portal's JSON locally (e-invoice schema / e-way bill schema) and upload it manually on the GST portal; bulk upload supported there. Signing/IRP registration cannot be replicated offline. |
| Connected GST upload (GSTR-1/3B) and GSTR-1 filing | NOT STARTED | Generate GSTR-1/3B JSON/CSV from books for manual portal upload. Filing always needs the portal. |
| GSTR-2A/2B download + auto-reconcile | NOT STARTED | Import the JSON downloaded from the portal and reconcile locally (same match engine as `tally.reconcile`, different shape). |
| IMS (Accept/Reject/Pending) | NOT STARTED | Import IMS CSV/JSON and maintain decisions in a local table; upload decisions manually. |
| Connected banking (ICICI, Axis, SBI, Kotak): bulk payment, live balances | NOT STARTED | Statement import (CSV/MT940) + local BRS; bulk payment files can be generated per bank format for manual upload. Live balance needs the bank. |
| Remote access via Tally.NET | NOT STARTED | Self-hosted: VPN/Tailscale/ZeroTier to the machine, or a shared folder — user-managed, no Tally.NET. |
| Data sync (HO ↔ branches) | NOT STARTED | File-based export/merge with conflict reports. Merging accounting data is a design problem; do not fake it. |
| TallyDrive backup (1–3 GB) | NOT STARTED | Local backup + the user's own cloud-synced folder; we never upload data ourselves. |
| Docs by Ira (AI document→voucher) | NOT STARTED | Local OCR (e.g. Tesseract) + suggest draft entries for human review. This is a candidate feature, not a commitment. |
| WhatsApp Business sharing | NOT STARTED | Export PDF and share it with the user's own WhatsApp client. |
| 7.1/7.2: personalised invoice templates, PO print templates, 30-day e-invoice login, GSTR-9 export, TDS/TCS FVU 1.2, UAE e-invoicing | NOT STARTED | Templates: our own layout engine. GSTR-9: local export. TDS FVU: generate the text file for the FVU tool. UAE: same e-invoice approach as India, different schema. |

## Tier 3 — Enterprise (TallyPrime Server on Gold)

| Feature | OpenTally | Alternative |
|---|---|---|
| High concurrency (two users, same period) | NOT STARTED | Not claimed. SQLite WAL allows concurrent readers, one writer; a future server process could queue writes. |
| Server-name access | NOT STARTED | A local server with a stable port/host (design). |
| Monitor (users, open companies, disconnect) | NOT STARTED | Append-only audit + connection log if a server exists. |
| Access control via Monitor | NOT STARTED | Needs the user/role model first (Tier 1). |
| Backup without downtime | NOT STARTED | SQLite `VACUUM INTO` online backup is the mechanism; not wired. |
| Server-level permissions for backup/restore | NOT STARTED | OS permissions / server admin role. |
| Windows service | NOT STARTED | A Windows service wrapper (e.g. NSSM or a native service) once a server exists. |
| Resource optimisation | NOT STARTED | Measure before claiming. |

## Add-ons

| Add-on | OpenTally | Alternative / note |
|---|---|---|
| Multi-Site Licence | Not applicable | OpenTally has no licence/site model. |
| Tally Virtual User (virtual desktops/RDP) | Not applicable | OpenTally is a desktop app; running it over RDP is an OS concern, not licensed per user. |
| TallyPrime Cloud Access | NOT STARTED | User-hosted VM/RDP; we do not provide hosting. |
| TallyPrime Developer (TDL) | NOT STARTED, deferred | TDL is proprietary; a plugin API for OpenTally is a separate design, not TDL compatibility. |
| Tally Plug-Ins | NOT STARTED | Same as above. |

## What "implement every tier feature" means here

It is not done and cannot be done in one pass. The honest split:

1. **Offline core gaps** (Tier 1): bill-wise, cost centres, interest, multi-currency, budgets,
   batches, BoM/job work, GST voucher fields/invoices, payroll, cheque/BRS, more reports, backup,
   users/security, languages. These are ordinary features and can be built incrementally; each must
   land with store + action + UI + tests.
2. **Connected services** (Tier 2): the offline half (export/import files, local reconciliation,
   statement matching) is buildable; posting to GST/banks/WhatsApp/IRP needs credentials and network
   integrations and can never be fully offline. Alternatives above are the plan.
3. **Enterprise** (Tier 3): requires a server and concurrency design first. Until then the README and
   UI must state single-user, one-writer behaviour.

Do not read this file as a claim that the features exist. It is the roadmap and the boundary.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
