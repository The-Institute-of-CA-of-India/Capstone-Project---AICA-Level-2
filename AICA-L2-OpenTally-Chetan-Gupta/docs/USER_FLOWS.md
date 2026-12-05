# User flows — release 1

Journeys a user must complete without a dead end. Steps marked ▣ are the seams our tests target.

## F1 — Set up a company

1. App opens on a company list (empty state: "No companies yet — create one").
2. `Create Company`: name, financial year beginning, books beginning, GSTIN (optional), state.
3. On save ▣ company folder + SQLite file are created, the 28 predefined groups are seeded, `Main
   Location` godown exists, opening balances are zero.
4. Company opens to the Gateway menu with the period shown in the header.

Failure: duplicate name, invalid GSTIN, books-begin before FY start → field-level message, nothing written.

## F2 — Enter masters

1. From the Gateway: `Create → Ledger` / `Stock Item`.
2. Ledger: name, group (dropdown of seeded groups), opening balance with Dr/Cr choice, GSTIN for
   parties, bank flag.
3. Stock item: name, unit, GST rate, HSN, opening quantity and rate.
4. List screens show created masters, searchable by typing.

Failure: duplicate ledger name (case-insensitive), negative opening quantity, unknown unit.

## F3 — Post a sales invoice (the primary path)

1. `Vouchers → Sales`; date defaults to today (period-limited).
2. Party ledger selected from a searchable list of sundry debtors.
3. Item lines: item, godown, quantity, rate; GST computed per item (intra-state split by default).
4. Totals panel shows taxable value, CGST, SGST, round-off, grand total.
5. Save ▣ validates, posts in one transaction, assigns the next number, writes the audit row.
6. On success the voucher prints/previews; on failure the user stays on the form with issues marked.

## F4 — Find and drill

1. `Reports → Day Book` for a period lists vouchers (date, type, number, party, amount).
2. Enter on a row ▣ opens the voucher.
3. From a voucher, selecting the party ledger opens the ledger statement filtered to that period.

## F5 — Read the books

1. `Reports → Balance Sheet` as of a date: assets/liabilities grouped by nature, net profit shown,
   difference row must be 0.
2. `Reports → Profit & Loss` for the period: income, expenses, net profit.
3. `Reports → Trial Balance`: ledger rows with debit/credit totals and a totals row that ties.
4. `Reports → Stock Summary`: closing quantity and value per item.

## F6 — Bring data in from TallyPrime

1. User exports from Tally (masters or vouchers) to an XML file.
2. `Import → Tally XML` picks the file and runs a **dry run** first: counts of will-create,
   will-skip, rejected with reasons.
3. Confirming applies it in one transaction ▣; a failure leaves the company unchanged.
4. The import summary is printable and kept in the audit log.

## Non-flows that must fail honestly

- Opening a company file written by a newer schema: refuses with the version, does not "try anyway".
- Posting into a locked period: refused, with the lock date named.
- A report for a period with no vouchers: shows a real empty state, not zeros pretending to be data.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
