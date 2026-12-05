# Feature inventory — OpenTally vs TallyPrime

Statuses describe **our build**, not TallyPrime:

- **IMPLEMENTED** — works end to end in OpenTally (store + registry; UI where noted).
- **PARTIAL** — a real subset works; the note says exactly what is missing. Nothing else is implied.
- **NOT STARTED** — no implementation; the UI must show it as unavailable rather than silently omit it.
- **DEFERRED** — deliberately out of release 1 (see `docs/PARITY_CHECKLIST.md`).
- **BLOCKED** — needs an artefact from the target (captured export/screenshots).
- **VERIFIED** — exercised against the running target. **No row is VERIFIED yet**; TallyPrime was
  never exercised in this session. "TESTED" below means our tests, never target parity.

The tier matrix (Free/Educational, Silver/Gold + TSS, Enterprise/TallyPrime Server + add-ons) and
offline alternatives for online-only features are in **`docs/TALLY_TIERS.md`**.

## A. Company and workspace

| ID | Feature | Status | Note |
|---|---|---|---|
| A1 | Create company: name, mailing name/address, FY beginning, books beginning, GSTIN, state, base currency, formal name, contact details, TallyVault password | PARTIAL | `company.create` takes name, `fyStart`, `booksBegin`, `gstin`, `stateCode`; no mailing/contact/currency/vault fields yet. TESTED (store + registry). |
| A2 | Select / alter / shut company; multi-company open list; change data folder | PARTIAL | create/list/open/close/current and a company menu exist; alter-company, folder picker and multi-open tabs do not. |
| A3 | F11 Company Features panel (accounting, inventory, payroll, statutory, banking, multi-currency, cost centres, audit trail, job work, e-invoicing …) | NOT STARTED | No feature flags; absent modules are absent, not gated. |
| A4 | F12 Configure panel per screen | NOT STARTED | Footer says F12; no panel. |
| A5 | Security control: user roles, per-report/voucher rights, passwords | NOT STARTED | Single local user; every invoke records one actor string. |
| A6 | Audit trail / edit log | PARTIAL | Append-only `audit_log` with UPDATE/DELETE triggers; create/alter/reverse rows. No trail UI/report. TESTED (store). |
| A7 | Backup / restore / repair / split / migrate | NOT STARTED | — |
| A8 | Activation, licence, educational mode limits | NOT STARTED | No activation or licence gate in the app (legal licence: DEC-016). |
| A9 | Multi-user, TallyPrime Server, remote/browser access, sync | NOT STARTED | Single-user desktop. Online equivalents in `TALLY_TIERS.md`. |
| A10 | Data path portability | PARTIAL | One SQLite file per company under a configurable data root; copying a company folder is untested. |

## B. Masters

| ID | Feature | Status | Note |
|---|---|---|---|
| B1 | Predefined account groups (28) with nature, parent, behaves-like-sub-group | IMPLEMENTED | 28 seeded groups with natures and parents. TESTED. Behave-like-sub-group not modelled. |
| B2 | Ledgers: opening balance, bill-wise, cost centre, bank details, GST details/registration, TDS/TCS, payroll, statutory, credit period/limits | PARTIAL | name, group, opening balance, cash/bank flags, GSTIN, and **bill-wise** (`bill_wise` flag, migration 0004). Cost centre, TDS/TCS, payroll, credit period/limits absent. TESTED for stored fields. |
| B3 | Cost centres, categories, classes | NOT STARTED | — |
| B4 | Budgets and control | NOT STARTED | — |
| B5 | Currencies, exchange rates, multi-currency | NOT STARTED | — |
| B6 | Stock groups, categories, simple/compound units, alternate units | PARTIAL | Stock items with a plain unit string; no groups/categories/compound units. |
| B7 | Stock items: UQC, GST rate/HSN, batches, valuation, reorder level, opening balance & rate, MRP | PARTIAL | name, unit, GST rate, HSN, opening qty/rate, godown. No batches/MRP/reorder/valuation choice (moving average only). TESTED. |
| B8 | Godowns/locations and stock transfers | PARTIAL | Godown create/list, `Main Location` auto-seeded, stock journal posts; no per-line godown UI. |
| B9 | Voucher types: numbering, prefix/suffix, behaviour, print title | PARTIAL | Automatic numbering per type per FY; no configurable prefix/suffix/behaviour. |
| B10 | Price levels/lists, discount structures | NOT STARTED | — |
| B11 | Batches: mfg/expiry, batch-wise details | NOT STARTED | — |
| B12 | Payroll masters | NOT STARTED | — |
| B13 | Statutory masters: GST classification, HSN/SAC, TDS/TCS nature, duty | NOT STARTED | HSN is a stock-item string only. |
| B14 | Master display/alter, multi-master alter, import/export | PARTIAL | create/list through the registry and Chart of Accounts; no alter or multi-alter; Tally masters preview only. |

## C. Vouchers (transactions)

| ID | Feature | Status | Note |
|---|---|---|---|
| C1 | Accounting voucher types: Payment, Receipt, Contra, Journal, Sales, Purchase, Credit Note, Debit Note | IMPLEMENTED | Plus Stock Journal, all through one validated post path. TESTED (core + store). |
| C2 | Inventory voucher types: Stock Journal, Physical Stock, Delivery/Receipt Note, Rejection, Manufacturing, Material/Job Work | PARTIAL | Stock Journal only; others absent. |
| C3 | Order voucher types and order → invoice linkage | NOT STARTED | — |
| C4 | Payroll and attendance vouchers | NOT STARTED | — |
| C5 | Bill-wise, cost centre/category, batch, godown, due date, post-dated, optional/reversing, memorandum, narration | PARTIAL | Narration, godown movement and **bill allocations** (NEW / AGAINST_REF / ADVANCE / ON_ACCOUNT / OPENING with bill and due dates) on bill-wise ledgers. Cost centre, batch, post-dated, memorandum and optional/reversing vouchers absent. TESTED (store + registry + offline assistant path). |
| C6 | GST on vouchers: party GSTIN, place of supply, auto tax ledgers, HSN, nature, reverse charge | NOT STARTED | Vouchers carry ledger lines; no GST fields. |
| C7 | TDS/TCS at voucher level | NOT STARTED | — |
| C8 | Foreign-currency vouchers and forex gain/loss | NOT STARTED | — |
| C9 | Banking: cheque printing, reconciliation, e-payment, deposit slips | NOT STARTED | — |
| C10 | Item-invoice vs accounting-invoice, numbering, duplicate/reference numbers | PARTIAL | Accounting-mode vouchers, automatic numbering; no item-invoice mode or extra reference fields. |
| C11 | Alter / cancel / delete with audit trail | IMPLEMENTED | Alter supersedes + audit row; reverse nets to zero; posted rows refuse UPDATE/DELETE at SQLite level. TESTED. Cancel/delete absent. |
| C12 | Voucher print/preview/e-mail/export | NOT STARTED | — |

## D. Reports

| ID | Feature | Status | Note |
|---|---|---|---|
| D1 | Balance Sheet, P&L, Trial Balance, Day Book, Ledger, Cash/Bank Book, Group Summary/Vouchers, Sales/Purchase/Journal registers | PARTIAL | Six implemented and shown in the UI: BS, P&L, TB, Day Book, Ledger statement, Stock Summary (+ fiscal-year period). Cash/Bank book, group summary and registers absent. TESTED + journey. |
| D2 | Outstandings, ageing, bill-wise, statements | PARTIAL | Bills Receivable / Payable with due-date ageing (`reports.outstandingBills`, desktop screen): references, original/settled/outstanding, overdue days, receivable vs payable totals. Ledger statements exist for one ledger. No interest, credit limits or party statements. TESTED (store + assistant). |
| D3 | Inventory: Stock Summary, Godown Summary, Age/Movement Analysis, Reorder, Physical Stock Register | PARTIAL | Stock Summary with moving average; the rest absent. |
| D4 | Cost-centre reports | NOT STARTED | — |
| D5 | Budget variance/scenarios | NOT STARTED | — |
| D6 | Cash/Funds Flow, Ratio Analysis, comparative/multi-period | NOT STARTED | Listed as unavailable in the UI. |
| D7 | Payroll reports | NOT STARTED | — |
| D8 | GST reports: GSTR-1/3B, 2A/2B, HSN summary, liability, e-invoice/e-way | NOT STARTED | — |
| D9 | Audit-trail report, exception reports, memorandum register | NOT STARTED | The log exists; no report. |
| D10 | Report actions: drill-down, F12, filter, Go To, columnar, export, print, save view | PARTIAL | Period/as-of selection and drill ids (`vouchers.get`); UI drill-through, filter, export and print absent. |

## E. UI / UX

| ID | Feature | Status | Note |
|---|---|---|---|
| E1 | Gateway, menu hierarchy, right button panel, bottom toolbar, title/info panel | IMPLEMENTED | Own Tally-style chrome (navy/sky/rail/bottom bar), Gateway split view, keyboard menu. TESTED via journey. |
| E2 | Keyboard map: F2 date, F3 company, F11 features, F12 configure, Esc, Enter, PgUp/PgDn | PARTIAL | Implemented + unit-tested + journey-asserted in our build: Alt+F (find focus), Alt+C and Alt+F3 and F3 (company), K, C, A, arrows/Enter, Q, Esc, F1 (help). F2/F11/F12/PgUp/PgDn absent — footer shows F12 without a panel (documented gap). Not compared with the target. |
| E3 | Mouse click, double-click drill, right-click menu | PARTIAL | Click on menu/company rows and buttons; no double-click drill or context menu. |
| E4 | Calculator, date picker, Switch To, Go To, on-screen search | PARTIAL | Find box (Alt+F) filters companies; calculator/date picker/Go To absent. |
| E5 | Validation messages, dialogs, confirmations, warnings | PARTIAL | Inline error/empty states with typed codes; no modal confirmations. |
| E6 | Splash, loading/progress, long-report feedback | NOT STARTED | — |
| E7 | Themes/colour modes, font size, zoom | NOT STARTED | One fixed palette. |
| E8 | Multi-language UI/dictionaries | NOT STARTED | English only. |
| E9 | Print preview/page setup/printer | NOT STARTED | — |
| E10 | Context help (F1), help pane, tooltips | PARTIAL | F1 help panel with the implemented shortcut list and unavailable notes; no context-sensitive help/tooltips. |
| E11 | Dashboard on company load | NOT STARTED | Deliberately off in the target too. |
| E12 | Accessibility: focus visibility, contrast, keyboard-only completion | NOT STARTED | No audit performed; keyboard journey covers the main path only. |

## F. Data and integration

| ID | Feature | Status | Note |
|---|---|---|---|
| F1 | Company data as a local folder; multi-company | IMPLEMENTED | One SQLite DB per company + migrations; list/open/close. Our format, not `.900`. |
| F2 | XML gateway EXPORT/IMPORT/EXECUTE with TDL collections | PARTIAL | Read-only envelope preview (`tally.preview`) and read-only reconcile against an open company (`tally.reconcile`); no HTTP gateway client, no write/import. Fuzz/perf-tested parser. |
| F3 | ODBC driver/DSN | NOT STARTED | Deferred. |
| F4 | TDL customisation | NOT STARTED | Deferred. |
| F5 | Import/export XML, CSV, Excel, PDF | PARTIAL | Tally XML preview + multi-file batch only; CSV/Excel/PDF and Tally XML generation absent. |
| F6 | Backup/restore/split/repair | NOT STARTED | — |
| F7 | Immutable audit log | PARTIAL | Append-only table with triggers, rows on create/alter/reverse; no UI. |
| F8 | Remote access/server/sync | NOT STARTED | Online; offline alternative in `TALLY_TIERS.md`. |
| F9 | e-invoice, e-way bill, banking, e-mail, WhatsApp | NOT STARTED | Online; offline alternatives documented, not implemented. |

## G. Domain correctness

| ID | Feature | Status | Note |
|---|---|---|---|
| G1 | Double-entry invariants: balanced vouchers, tallies, no orphan postings | IMPLEMENTED | Enforced in core + DB guards. TESTED. |
| G2 | FY, period selection, books beginning, opening balances | IMPLEMENTED | DateRange per report + fiscal-year default; ledger/stock openings. TESTED. |
| G3 | Rounding/precision; Indian digit grouping | IMPLEMENTED | Integer paise end to end; `formatIndian`. TESTED. Voucher-level tax rounding rules absent. |
| G4 | Inventory valuation: FIFO, weighted average, standard, last cost | PARTIAL | Moving average only. |
| G5 | GST computation incl./excl., cess, reverse charge, rounding | PARTIAL | GST split on sales/purchase lines in core reports; no cess/RCM. TESTED for the implemented split. |
| G6 | Interest and bill ageing | PARTIAL | Bill ageing by due date implemented inside `reports.outstandingBills`; interest calculation is not built. TESTED for ageing. |
| G7 | Audit-trail completeness (who/what/when, no deletion) | PARTIAL | Actor/what/when rows; actor is a caller string, not an authenticated user; no report. |

## H. Output and printing

| ID | Feature | Status | Note |
|---|---|---|---|
| H1 | Invoice formats: tax invoice, bill of supply, layouts | NOT STARTED | Original Tally layouts are proprietary — we would design our own. |
| H2 | PDF generation, e-mail delivery, batch print | NOT STARTED | — |

## Totals

A 10 · B 14 · C 12 · D 10 · E 12 · F 9 · G 7 · H 2 = **76 rows**

- IMPLEMENTED: **8** (B1, C1, C11, E1, F1, G1, G2, G3) — every one tested in our build.
- PARTIAL: **29** — the note is the contract; nothing outside it is claimed.
- NOT STARTED: **39**.
- VERIFIED against TallyPrime: **0** (target never exercised here).

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
