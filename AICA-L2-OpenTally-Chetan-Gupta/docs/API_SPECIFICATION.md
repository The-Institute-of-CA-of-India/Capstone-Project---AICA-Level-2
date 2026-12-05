# API specification — integration with TallyPrime

Two different "APIs" exist here and must not be confused:

1. **Our internal action registry** (planned) — the only way the OpenTally UI, CLI and automation
   reach the domain. Typed input/result per action; no ad-hoc IPC.
2. **Tally's external integration surface** — how OpenTally reads data out of, and writes vouchers
   into, a running TallyPrime installation.

## Our action registry (implemented, 29 actions)

Every UI, CLI and automation path goes through one registry: a named action with a validated input,
a typed result and typed errors. IPC channel names are the action names; there is no second path to
the store.

| Group | Actions |
|---|---|
| Company | `company.create` `company.open` `company.close` `company.current` `company.list` |
| Masters | `masters.groups.list/create` `masters.ledgers.list/create` `masters.items.list/create` `masters.godowns.list/create` |
| Vouchers | `vouchers.post` `vouchers.alter` `vouchers.reverse` `vouchers.get` `vouchers.list` (post/alter accept optional `bills` allocations) |
| Reports | `reports.trialBalance` `reports.balanceSheet` `reports.profitAndLoss` `reports.dayBook` `reports.ledger` `reports.stockSummary` `reports.outstandingBills` `reports.fiscalYear` |
| Audit | `audit.list` |
| Tally XML (read-only) | `tally.preview` `tally.reconcile` |

Bill-wise allocation fields: `ledgerId`, `type` (`NEW` | `AGAINST_REF` | `ADVANCE` | `ON_ACCOUNT` |
`OPENING`), `reference` (≤64 chars), `amount` (positive paise), optional `billDate`/`dueDate`. The
ledger must have `billWise: true`; a ledger's allocations must total its voucher entry; a `NEW`
reference cannot be opened twice; `AGAINST_REF` must exist and not exceed its outstanding. Codes:
`bill.not-enabled`, `bill.entry`, `bill.total`, `bill.reference`, `bill.amount`, `bill.date`,
`bill.not-found`, `bill.duplicate`, `bill.over-settled`, `bill.settled` (a reverse or alter would leave a
bill settled for more than it was opened; undo the settlement first). A bill's date and due date come
only from the allocation that opened it, and an as-of report ignores reversals dated after it.

Agent harness (additive, same core): every action is also exposed to the AI as a schema-validated
tool named `tally__<group>__<action>` (e.g. `tally__vouchers__post`), executed through
`registry.invoke`, plus `ui__navigate`. MCP tools are namespaced `mcp__<server>__<tool>`. With no
model connected the chat runs a deterministic local planner over the same actions.

Errors: `{ code, message, field?, issues? }` — the same `Issue` shape the core returns, so the UI,
CLI and tests assert on identical codes. Boundary failures use `action.input`,
`action.no-company` and `action.unknown`; store and parser errors pass through with their own codes
(see the catalogue below).

## Tally XML gateway (configuration observed; one envelope captured)

Verified from `tally.ini` on this machine:

```
ServerPort=9000            ; HTTP server for XML requests
Enable ODBC Server=Yes
Tally Gateway Server=localhost:9999
```

Observed 2026-12-05 in `C:\Program Files\TallyPrime\Transactions.xml` (33,226 bytes, UTF-16LE with
BOM). It is genuine Tally XML, but it is an **Import Data** envelope, not an export:

- `<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>…`
- `REPORTNAME` says `All Masters` even though the payload is one voucher; `SVCURRENTCOMPANY` names the
  company. `REPORTNAME` alone can therefore not be trusted to describe the contents.
- Two `TALLYMESSAGE` blocks: a `VOUCHER` (Payment, `DATE` 20260401, `VOUCHERNUMBER`, `PARTYLEDGERNAME`,
  two `ALLLEDGERENTRIES.LIST` with `LEDGERNAME`, `ISDEEMEDPOSITIVE` and signed `AMOUNT`; all allocation
  lists empty) and a `COMPANY` block holding `REMOTECMPINFO.LIST` metadata.
- Amount convention confirmed: debit line is `ISDEEMEDPOSITIVE=Yes` with a negative `AMOUNT`, credit
  line is `No` with a positive amount. `&#4;` appears as a numeric entity in unused fields.

This confirms voucher tag names and the amount convention; it contains **no ledger, group or
stock-item masters**, so it cannot seed a company on its own.

`packages/tally-xml` parses this shape **read-only**: `previewTallyExport` / `previewTallyExportFile`
return counts, per-entity ready/rejected reasons, voucher totals and warnings. Ledgers, groups and
stock items are previewed by **identity only** (name, duplicates, missing name); fields whose export
shape has not been observed — `PARENT`, `OPENINGBALANCE`, `BASEUNITS`, `GSTRATE` — are deliberately
not read or validated, so a dry run cannot report a guessed mapping. Limits: 16 MiB, depth
64, 200,000 elements, 64 attributes per element, 1,000,000 characters per text node; DOCTYPE/ENTITY
are refused; UTF-8 and UTF-16 (BOM) are decoded explicitly; only exact 2-decimal rupees are accepted.
No store access happens in this package.

### Inspecting a file: `npm run tally:preview`

```sh
npm run tally:preview -- "C:/path/to/tally-export.xml"
```

Runs the same read-only dry run over one file and prints:

- the path, then one header line with `TALLYREQUEST` (and whether it classifies as import/export),
  `REPORTNAME` and `SVCURRENTCOMPANY`, followed by file size, element count and maximum depth;
- master counts per type (ledgers, groups, stock items) with ready/rejected split;
- one block per voucher: number, Tally type and the mapped `VoucherTypeId`, date, status, party,
  narration, every ledger entry with its Dr/Cr amount, the total, balanced/unbalanced, and the number
  of inventory lines that were counted but not imported;
- `Unsupported tags` when the file carries entity tags the dry run does not know;
- a numbered `Issues` list with severity, entity (file/voucher/master) and typed code, plus the
  human-readable message. Master rejections and undeclared-ledger warnings appear here once, not
  repeated as separate sections.

`--json` prints the same summary as JSON instead of text: the `TallyImportSummary` object with an
added `file` key first, so a script can read `counts`, `vouchers`, `issues` and `stats` directly.
Use `npm run --silent tally:preview -- --json <path>` for machine consumption — without
`--silent`, npm prints its own script banner to stdout before the JSON.

Exit codes: **0** when the file parses, even if entities are rejected or warnings are reported (the
printed summary is the result); **1** when no argument is given (usage goes to stderr) or when the
file or XML is refused, in which case the typed code and message are printed to stderr and nothing
else (single-file shape).

### Batch and directory preview

Tally exports vouchers per type, so several files usually belong together:

```sh
npm run tally:preview -- "C:/exports"                 # every top-level *.xml in the folder, sorted
npm run tally:preview -- --json sales.xml purchase.xml
npm run tally:preview -- --json "C:/exports/payment.xml" "C:/exports"
```

With more than one file (or any directory) the output is a `BatchPreview`:

```json
{
  "files": [{ "file": "…", "summary": { "…": "TallyImportSummary" } }],
  "errors": [{ "file": "…", "code": "xml.unclosed", "message": "…" }],
  "totals": { "files": 2, "vouchers": { "total": 2, "ready": 2, "rejected": 0 } },
  "duplicates": [
    { "key": "PAYMENT|7|2026-04-01",
      "occurrences": [{ "file": "…", "number": "7", "date": "2026-04-01", "type": "PAYMENT", "amount": 4400 }] }
  ]
}
```

- Totals aggregate `vouchers`/`ledgers`/`groups`/`stockItems` counts across files.
- `duplicates` lists vouchers with the same `type|number|date` in **two or more different files**
  (the same voucher exported twice). Rejected vouchers are excluded; duplicates inside one file are
  already visible in that file's own issues.
- A bad file no longer aborts the batch: it lands in `errors`, the rest are still previewed, and the
  process exits 1. Text mode prints per-file blocks, batch totals, duplicate groups and errors.
- A directory with no `.xml` files is refused with `file.no-xml`. Only the top level is scanned.
- Single-file output is unchanged (`{file, ...summary}` / the text block) so existing scripts keep
  working.

### Reconciling a file against an open company

The desktop registry exposes `tally.reconcile` (read-only). It parses the export and compares it with
the currently open company using the store's read methods; it never writes.

| Input | Type | Notes |
|---|---|---|
| `path` | string | XML export to compare |
| `identity` | `"number-date-type"` (default) or `"number-date"` | see below |

Result (`TallyReconciliation`):

- `vouchers[]`: per file voucher — `matches` (same identity and amount), `amount-differs` (with
  `fileAmount` and `companyAmount` in paise), `missing-in-company`, or `rejected` (with the first
  issue code).
- `masters.ledgers/groups/stockItems[]`: `exists` / `missing-in-company` by name; ledgers carry the
  company group as `detail`.
- `companyOnly[]`: vouchers in the company that the file does not contain.
- `counts`: totals for each of the above.

**Identity decision (DEC-012):** the default is `number-date-type`, because Tally voucher numbers
are allocated per voucher type and fiscal year; ignoring the type would match a Payment `#1` to a
Sales `#1` on the same date. `number-date` exists for files whose voucher type does not map. A Tally
GUID is not parsed yet (the observed envelope has none), so it cannot be an identity; when an export
carrying GUIDs is captured, `guid` becomes a third mode rather than replacing these two.

Read-only by construction: the command calls `previewTallyExportFile` only. It opens no store, runs
no migration, writes no company data and does not touch the Tally gateway; the file is read, size
checked, decoded and parsed in memory. It never prints file contents beyond the fields above, so an
export containing company data can be inspected without pasting the file into a chat or a commit.

### What to export for the next step (M4 writes)

In TallyPrime, for the sample company:

1. **E: Export → Data → All Masters** (ledgers, groups, stock items) as **XML**.
2. **E: Export → Data → Vouchers** for the full date range as **XML** (or one file per voucher type).
3. Keep UTF-8 or UTF-16 as Tally writes it; both are now handled. Do not rename the file extension
   away from `.xml`.

The expected header is `<TALLYREQUEST>Export Data</TALLYREQUEST>` with `TALLYMESSAGE` entries. The
export **collection** shapes below remain unverified until such a file is captured; the dry run will
list any tag it does not recognise instead of guessing.

Planned read operations (dry-run first, never writes until verified):

| Purpose | Operation | Notes |
|---|---|---|
| List companies | `Export` collection of companies | confirms company names and FY |
| Ledgers with groups and openings | `Export` ledger collection with `$Name,$Parent,$OpeningBalance` | maps to our `ledgers`/`groups` |
| Stock items | `Export` stock item collection | maps to `stock_items` |
| Vouchers for a period | `Export` voucher collection with date filter | maps to vouchers + entries |
| Trial balance / BS export | report export | used as a reconciliation oracle in tests |

Planned write operation (much later, behind an explicit flag): create a voucher via `Import`.

### Limits and safety we impose

- Requests are built by us, never replayed from a file.
- Responses are parsed with a maximum byte size, node count and depth; a violation is a typed error,
  not a partially imported company.
- Writes are off by default and require an explicit enable switch; a failed write leaves no partial
  state because the entire import runs in one transaction.
- Credentials: Tally's gateway here needs none; if a deployment enables authentication, no credential
  is ever stored in a company file or in logs.

These are measured, not argued: `packages/tally-xml/test/fuzz.test.ts` mutates and truncates a
synthetic envelope (deterministic PRNG) and asserts every input either parses or throws a
`TallyXmlError` — never an uncaught exception, hang, or limit bypass — and `performance.test.ts`
parses a 200,000-element file at the element limit in well under a second while 200,001 elements
fail immediately with `xml.too-many-elements`. Byte limits fail before allocation. Keep both tests
when changing the parser.

## Error-code catalogue

Three namespaces, three meanings:

- **`xml.*`** — the parser refused the file. Always thrown as `TallyXmlError` before any entity is
  previewed; there is no partial result. Fix the file (usually: re-export) and retry.
- **`file.*`** — the path could not be turned into a file. Thrown by the preview command/action.
- **`tally.*`** — the XML parsed but an entity is rejected or warned about. These are `Issue`s on
  the summary/voucher/master, each with `severity`. A rejected entity is reported but does not abort
  the file; inspect the entity and re-export or fix it in Tally.

### `xml.*` — fatal parser errors (thrown)

| Code | Cause | Fix |
|---|---|---|
| `xml.too-large` | File exceeds 16 MiB. | Export a narrower date range, or one file per voucher type, then use batch preview. |
| `xml.encoding` | Bytes are not valid UTF-8/UTF-16 or a declared encoding is unsupported. | Re-export XML from Tally; do not re-save the file in an editor that changes encoding. |
| `xml.trailing` | Content after the closing root element. | Remove concatenated envelopes; export one envelope per file. |
| `xml.text-too-long` | A single text node exceeds 1,000,000 characters. | Re-export; the file is corrupt or not really a Tally export. |
| `xml.comment-unclosed` | `<!--` without `-->`. | Re-export; truncated/corrupt file. |
| `xml.cdata-unclosed` | `<![CDATA[` without `]]>`. | Re-export. |
| `xml.pi-unclosed` | `<?` processing instruction without `?>`. | Re-export. |
| `xml.bad-name` | Invalid element/attribute name. | Re-export; the file is garbled or hand-edited. |
| `xml.malformed` | Generic syntax error not covered by a more specific code. | Re-export and check the file is a complete XML document. |
| `xml.unexpected-close` | A closing tag with no matching opening tag. | Re-export; nested envelopes concatenated are a common cause. |
| `xml.mismatch` | Closing tag does not match the open element. | Re-export; hand-editing usually causes this. |
| `xml.doctype` | `DOCTYPE` present. | Refused on purpose (XXE/entity-expansion safety). Export without a DTD. |
| `xml.unclosed` | End of file inside an element. | Truncated download/export; export again and verify the file size. |
| `xml.attribute-duplicate` | Same attribute twice on one element. | Re-export; do not hand-merge XML. |
| `xml.too-many-attributes` | More than 64 attributes on one element. | Suspicious/corrupt file; re-export. |
| `xml.too-many-elements` | More than 200,000 elements. | Split the export (date range or voucher type) and use batch preview. |
| `xml.too-deep` | Nesting deeper than 64. | Suspicious file; re-export. Tally exports stay well under this. |
| `xml.root` | Root element is missing or is not `<ENVELOPE>`. | Export from Tally's Export Data (XML), not a report/HTML save. |
| `xml.entity` | Unsupported/undefined entity reference. | Re-export; hand-written entities are refused (only the built-in XML set is decoded). |

### `file.*` — path errors (thrown)

| Code | Cause | Fix |
|---|---|---|
| `file.not-file` | Path exists but is not a regular file (device, socket, …). | Pass the exported `.xml` file. |
| `file.unreadable` | Missing, locked by another process, or permission denied. | Close the program holding it, check the path, retry. |
| `file.no-xml` | A directory was given but has no top-level `.xml` files. | Point at the export folder (top level only) or pass files explicitly. |

### `tally.*` — per-entity issues (reported, not thrown)

| Code | Severity | Cause | Fix |
|---|---|---|---|
| `tally.request` | error (file) | `TALLYREQUEST` missing or not import/export. | Export with Export Data; an unsupported request cannot be previewed. |
| `tally.empty` | error (file) | Envelope has no `TALLYMESSAGE` entities. | Export again; empty exports usually mean no data matched the range. |
| `tally.voucher-type` | error (voucher) | `VOUCHERTYPENAME` missing or not a known type. | Map the type in Tally or re-export; unknown types are rejected, never guessed. |
| `tally.voucher-date` | error (voucher) | Missing/unparsable `DATE`, or date outside the company FY. | Check the export date range; open the matching FY company. |
| `tally.voucher-cancelled` | error (voucher) | `ISCANCELLED`/`ISDELETED` is Yes. | Optional vouchers are intentionally not imported; include them only after deciding a policy. |
| `tally.voucher-entries` | error (voucher) | Fewer than two ledger entries. | Re-export; a one-sided voucher is invalid for import. |
| `tally.unbalanced` | error (voucher) | Debit total ≠ credit total. | Re-export or fix the voucher in Tally; OpenTally will not force-balance. |
| `tally.inventory-not-imported` | warning (voucher) | Inventory lines present; only the ledger side is read. | Expected until inventory import is implemented; the voucher is still previewed. |
| `tally.ledger-missing` | warning (voucher) | A ledger used by the voucher is not declared in this export. | Export **All Masters** and **Vouchers** together; import masters first. |
| `tally.ledger-name` | error (voucher) | Ledger entry has no `LEDGERNAME`. | Re-export; corrupt/hand-edited file. |
| `tally.amount` | error (voucher) | `AMOUNT` missing, unparsable, or not exact 2-decimal rupees. | Re-export; do not reformat amounts by hand. |
| `tally.master-name` | error (master) | Ledger/group/stock item has no `NAME`. | Re-export All Masters. |
| `tally.duplicate` | error (master) | Same master name appears twice in the file. | Export a single masters file; merged exports can repeat masters. |

Troubleshooting order: (1) is it `file.*`? fix the path; (2) is it `xml.*`? re-export — hand-editing
is not supported; (3) `tally.*` errors mean the XML is valid but the data is not importable — fix it
in Tally; (4) warnings are informational and entities still preview. The same codes appear in the
CLI, the desktop preview and `tally.reconcile`.

## ODBC

`Enable ODBC Server=Yes` is set and `ODBC.INI`/`ODBCINST.INI` were touched by the installer, but this
PowerShell session reported **no Tally ODBC driver**. ODBC is therefore recorded as *available in
principle, unverified on this machine* and is not part of release 1.

## Compatibility statement (for the README)

"OpenTally can read and preview masters and vouchers exported from TallyPrime's XML gateway and can
reconcile an export against an open company; it does not read `.900` company files." Read-only
preview/reconcile is implemented for observed envelopes; writing Tally XML and the export-collection
half of that sentence stay unimplemented/unverified until a real export is captured.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
