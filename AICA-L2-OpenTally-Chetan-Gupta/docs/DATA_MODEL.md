# Data model — OpenTally

Release-1 entities. All money columns are `INTEGER` **paise**; quantities are `INTEGER` **milli-units**
(2.5 => 2500); dates are `TEXT` `YYYY-MM-DD`; ids are UUIDv4 strings. No floats anywhere.

## Tables

### `company`
| Column | Type | Notes |
|---|---|---|
| id | TEXT PK | |
| name | TEXT | unique within a data root |
| fy_start, books_begin | TEXT | ISO dates; vouchers before `books_begin` rejected |
| gstin, state_code | TEXT NULL | GSTIN validated on write |
| currency | TEXT | `INR` in release 1 |
| created_at, updated_at | TEXT | ISO timestamps |

### `groups`
`id, name, nature (ASSETS|LIABILITIES|INCOME|EXPENSES), parent_id NULL, is_primary INTEGER`

### `ledgers`
`id, name, group_id, opening_paise (signed: +debit), is_bank, is_cash, gstin NULL, created_at`
Invariant: `group_id` must exist; name unique case-insensitively per company.

### `stock_items`
`id, name, unit, hsn NULL, gst_rate_bp, opening_qty_milli, opening_rate_paise`
`gst_rate_bp` is basis points (18% => 1800). Unit is from the supported set until compound units land.

### `godowns`
`id, name` — at least one (`Main Location`) created with every company.

### `vouchers` (one row per revision)
`id, type, number, fy, date, narration NULL, revision, status (POSTED|SUPERSEDED|REVERSED), parent_id NULL, reverses_id NULL, created_at, created_by`
Invariants: `(type, fy, number)` is unique among rows whose status is not `SUPERSEDED`; `date >=
books_begin` (checked by core). Posted columns are immutable through a trigger — only `status` may
move POSTED → SUPERSEDED/REVERSED, once. Alter inserts revision `n+1` with the same number and
`parent_id` pointing at the old row; reverse inserts an opposite voucher with `reverses_id` set and
moves the original to `REVERSED`. Both rows stay.

### `voucher_entries` (one row per ledger line)
`id, voucher_id, ledger_id, dr_paise, cr_paise`
Invariants: exactly one of `dr`/`cr` is non-zero (also a DB CHECK, along with integer types);
`SUM(dr) = SUM(cr)` per voucher is checked in core before insert. Entry rows are append-only by
trigger.

### `stock_movements` (one row per item line)
`id, voucher_id, item_id, godown_id, direction (IN|OUT), qty_milli, rate_paise`

### `audit_log` — append-only
`id, at, actor, action, entity_type, entity_id, before_json NULL, after_json NULL, trace_id`
Every master change and every voucher post/alter/reverse writes exactly one row. No UPDATE, no DELETE.

### `sequences`
`type, fy, next_number` — voucher numbering per type per financial year; allocated inside the
posting transaction so two writers cannot take the same number, and a rejected voucher consumes no
number because the transaction rolls back. Manual numbers are kept as entered and skipped by later
automatic allocation.

## On-disk layout (implemented in M1)

`<data root>/<company-slug>/company.db` — one SQLite database per company, so a company folder can be
copied or backed up as a unit and a corrupt company cannot take the others down. The `company` table
holds exactly one row. Migrations are `packages/store/migrations/NNNN_*.sql`, applied in order inside
a transaction, with `PRAGMA user_version` as the schema marker. `audit_log` rejects UPDATE and DELETE
through SQLite triggers, so the only way to add history is the store's append path. A second trigger
rejects a second `company` row: one database is exactly one company. Triggers stop UPDATE and DELETE
on any connection, but someone with the file and DDL access could drop a trigger — file permissions
and backups are the outer layer, not the schema.

## Derived, never stored

- Ledger balances, trial balance, balance sheet, P&L, stock quantities and valuation are computed
  from `voucher_entries` / `stock_movements`. No balance cache in release 1.
- Stock value uses moving average (as implemented in `packages/core/src/reports.ts`).
- Reports include vouchers whose status is POSTED or REVERSED and skip SUPERSEDED revisions, so an
altered voucher shows only its latest revision while a reversal and its original net to zero inside
the selected date range.

## Lifecycle rules

1. **Append-only postings.** Alter = write a new revision + audit row; delete = reversal voucher.
   Nothing is hard-deleted except an explicit "reset company" action that requires typing the
   company name.
2. **Period lock** (later milestone): a locked FY rejects postings before the lock date.
3. **Migrations** live in `packages/store/migrations/NNNN_*.sql`, applied in order inside a
   transaction, with `PRAGMA user_version` as the schema marker.
4. **Backup** = copy the company folder, or `VACUUM INTO` for a hot snapshot.

## Entity relationships

```
company 1─* groups 1─* ledgers
company 1─* stock_items    company 1─* godowns
vouchers 1─* voucher_entries ─* ledgers
vouchers 1─* stock_movements ─* stock_items, godowns
audit_log *─1 (any entity, by type/id)
```

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
