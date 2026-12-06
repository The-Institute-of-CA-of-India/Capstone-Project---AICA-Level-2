# Tally Insight – Developer Guide (read this first before making changes)

Install location: `C:\TallyLocalHost`. Start with `Start_Tally_Insight.bat` → http://localhost:8765

## Architecture
- **server.py** – Python 3.8+ standard library only (no pip installs). Two jobs:
  1. Pulls data from Tally's XML/HTTP server (default `localhost:9000`): companies, groups, ledgers (with closing balances), voucher types, cost centres, stock values, and the Day Book month by month.
  2. Serves `web/` and a small JSON API on `0.0.0.0:8765` (LAN).
- **web/engine.js** – pure accounting logic, no DOM. Works in the browser and in Node (`require('./web/engine.js')`), so it can be tested headless.
- **web/app.js** – UI: hash router (`#/route/arg?query`), sortable/exportable tables, SVG charts.
- **web/index.html, web/style.css** – shell and styling. No build step, no frameworks, no CDN (it must work offline on the LAN).
- **cache/** – one `*.json.gz` dataset + `*.meta.json` per company/period load. Safe to delete.
- **config.json** – tally_host, tally_port, listen_port, access_password (HTTP Basic auth when set), tally_timeout_seconds, balance_timeout_seconds.
- Ledger loading: one Ledger collection with OpeningBalance for the period plus COMPUTE fields `TIFromDt/TIToDt` (##SVFromDate/##SVToDate) so we learn which date Tally actually used (some releases ignore the requested period). If that date differs from the period start, vouchers are read from that date and the openings are rolled forward/back to the period start. Ledger field `open` = opening at period start; engine sets closing = open + vouchers. Tally closing balances are read only when the cross-check box is ticked (`read_closing_balances`, per primary group, stops on first timeout) and mismatches show as insight `tallyCheck`.

## Reading vouchers
`read_vouchers_month()` uses a date-filtered Voucher collection (`NATIVEMETHOD *`) first and Tally's Day Book report as fallback. A Day Book reply containing vouchers outside the requested dates is marked unreliable and not used again (seen on a real company: it returned only one day for any range). The first raw response of each method is saved as `cache/debug_<method>_<yyyymm>.xml`. If no vouchers are found at all, the load stops with an error instead of caching an empty dataset. Empty or failed months are retried week by week, then day by day, and finally without Tally's date formula; each month's outcome is in `monthStatus` and `cache/last_load_log.txt`.

## Data contract (cached dataset)
```
{ company, from, to, source: "tally"|"demo"|"zoho", booksFrom, loadedAt,
  groups:   [{name, parent, isRevenue, affectsGP, isDebit}],
  ledgers:  [{name, parent, closing, masterOpening, billwise, gstin, creditPeriod}],
  vtypes:   [{name, parent}],
  costCentres: [{name, parent, category}],
  stock:    {opening, closing, source},
  vouchers: [{g:guid, m:masterId, d:"YYYY-MM-DD", t:vchType, n:vchNo, p:party, r:narration, ref,
              x?: "cancelled"|"optional"|"postdated",
              e: [{l:ledger, a:amount, b?:[{n:billRef, t:billType, a}], c?:[{k:category, n:costCentre, a}]}] }] }
```
**Sign convention everywhere: Debit = positive, Credit = negative.** Tally XML is the opposite (Dr negative); server.py flips it on import via `-amount(...)`. Never mix conventions.

## Key engine rules (web/engine.js)
- `build(D)` builds the group tree (Tally reserved primary groups are seeded in `RESERVED`), attaches entries to ledgers, and aggregates op/dr/cr/cl per group.
- Closing balances come from Tally; **opening = closing − period movement** so figures always agree with Tally.
- Cancelled, optional and post-dated vouchers are excluded (`E.excluded`).
- P&L: revenue groups use period movement; `affectsGP` puts them in the Trading account. Stock comes from stock items unless it is held in Stock-in-Hand ledgers.
- Balance Sheet: P&L A/c = P&L ledger + revenue balances brought forward + `residual` (prior-period profit / opening difference) + current NP. Assets must equal liabilities; check this after any change.
- Ageing: `ageParty()` has FIFO and bill-wise methods. Bills that only have "Agst Ref" inside the loaded period are treated as part of the opening balance.
- Insights: `insights(E)` returns `{key, title, severity: high|medium|info, desc, cols, rows}`. Rows carry `_v` (voucher), `_l` (ledger) or `_d` (date) for drill-down. Add a new check by pushing another `add(...)`; any new column key needs an entry in `COLDEF` in app.js.

## Adding a report
1. Compute it in engine.js (keep it DOM-free) and export it in `API`.
2. Add `ROUTES.myreport = (parts, query) => html` in app.js, using `table(cols, rows, {rowLink, total, csv})`.
   Column types: `amt`, `samt`, `dc` (Dr/Cr), `date`, `int`, `pct`, `html`. Use `link`/`rowLink` so every figure drills down to a group/ledger/voucher (`hG`, `hL`, `hV`).
3. Add a `<a href="#/myreport">` in the sidebar in index.html.

## Testing
- Sample data: `python server.py --demo-only` writes a sample company into cache/ (it includes planted exceptions: debtor in credit, creditors in debit, negative cash, 40A(3), 269ST, duplicates, number gaps, suspense balance).
- Quick engine check in Node:
  ```
  node -e "const En=require('./web/engine.js');const E=En.build(require('./sample.json'));console.log(E.fin.assets,E.fin.liabTotal)"
  ```
  (Export a cached dataset to sample.json by gunzipping a cache file.)
- Before handing over: (a) Balance Sheet totals match, (b) every route renders with no "undefined"/"NaN", (c) Tally import still works against a real company.

## Constraints
- Read-only towards Tally: export requests only, never import/alter.
- Keep the no-dependency rule (standard-library Python, vanilla JS) so it runs on any office PC.
- Indian number formatting (en-IN), amounts in Rs, FY April–March defaults.

## Zoho Books source (server.py, read-only)
- OAuth Self Client (api-console.zoho.in); refresh token in `zoho.json`. Scopes: ZohoBooks.accountants.READ, contacts.READ, settings.READ, banking.READ. Free plan = 1,000 calls/day; one load is capped at 80 calls (`ZOHO_CALLS["max"]`), 0.65 s between calls.
- `config.json` `data_source` = tally | zoho. In Zoho mode Tally is never contacted and only the connected organisation's cached data is listed.
- `load_from_zoho()`: contacts, chart of accounts (`showbalance=true`), bank accounts, then `GET registers/{accountId}/transactions` with `filter_by=TransactionDate.CustomDate`, from/to (max 10 years per request) and NO account filter - on the real org this returns every account's lines in one paged reply, nested as `register_transactions.account_transactions[0].account_transactions` (`_zflat`). Fields: date, transaction_type, transaction_id, entity_number, reference_number, debit/credit, account_id, contact_id, transaction_details. Fallback: account_id list (50 per request), then only accounts with a balance.
- Opening balances at From = one extra summed read of entries before From, plus any opening-type lines (`opening_balance`, `*_ob_*`). Receivable/payable accounts are split into one ledger per contact. Quick refresh re-reads the last 30 days unless "Full reload" is ticked.

## Export for Zoho Books (zoho_export.py)
`GET /api/export_zoho?key=<cache key>&from=&to=&disguise=1[&info=1]` builds Zoho Books import CSVs from a cached Tally dataset and returns a zip (a copy is written to `zoho_export/`). Files: chart of accounts (Tally group -> Zoho account type via `TYPE_RULES`; names clashing with Zoho's default accounts get " - Tally"), customers/vendors (parties = ledgers under Sundry Debtors/Creditors), one balanced opening journal dated the day before From, and one manual-journal CSV per month (party lines -> Accounts Receivable/Payable + Contact Name; cost-centre allocations split into lines with the centre in Description). Disguise replaces party names (also inside other ledger names), cost centres, employee ledgers, company-name words, GSTIN/PAN (valid-format fakes starting XX, checksum correct) and long digit runs; narrations become "Tally <type> No. <n>". `Disguise_Key_DO_NOT_UPLOAD.csv` maps back. Round-trip test (export -> simulated Zoho -> load_from_zoho) matched all 1,239 ledger balances of the real company at 30-Jun-2026.
