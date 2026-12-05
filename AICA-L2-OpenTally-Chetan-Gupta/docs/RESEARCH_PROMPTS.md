# Research prompts for TallyPrime (hand these to a researcher)

Purpose: replace guesses with evidence. Every prompt says exactly what to capture and in what format.
Do not send real company data, real GSTINs or customer names; use a fictional company.

## Prompt 0 — rules for every task

> You are researching **TallyPrime 7.2** (released 12 Oct 2026) running on Windows 11, English UI,
> default theme. Use the installed product where possible; otherwise cite TallyHelp/official docs and
> say which. Never invent a menu path: if you could not see it, write "not observed".
> For every screenshot: capture the **whole application window at 1280×852**, PNG, with the window
> title visible, and note the exact click/key sequence that reached it. For every XML file: export
> with fictional data only, keep it as Tally wrote it (UTF-16 is fine), and say which menu produced
> it. Return a folder per task plus a short index (what each file is, steps, version/build shown in
> Help → About).

## Prompt 1 — first-run and Gateway (pixel + behaviour reference)

> Create a fictional company "Research Co" (FY 2026-04-01, books 2026-04-01, no GSTIN) in TallyPrime
> 7.2. Capture: (a) company creation form empty and filled; (b) Gateway of Tally immediately after
> creation; (c) Gateway with two companies in the list; (d) the right-side button panel and bottom
> toolbar; (e) F11 Company Features and F12 Configure panels; (f) Help → About. For each, record the
> exact key/mouse sequence, whether each element is clickable, and the text of every label. Also
> report the window's default size, font family/sizes you can identify, and the colours of the
> navbar, context bar, right rail, selected menu row and bottom bar (sample hex values if possible).

## Prompt 2 — keyboard map, key by key

> In one session, record what each key does **in the Gateway**, in a voucher entry screen, and in a
> report (Day Book). Keys: F1, F2, F3, F4, F5, F6, F7, F8, F9, F10, F11, F12, Alt+F1…Alt+F12,
> Alt+C, Alt+F3, Alt+F12, Ctrl+A…Ctrl+H, Ctrl+K, Ctrl+L, Ctrl+N, Ctrl+O, Ctrl+Q, Ctrl+R, Ctrl+T,
> Enter, Esc, Tab, Backspace, Delete, Home, End, PgUp, PgDn, arrows, +, -, /, *, @, !, and the
> single-letter menu keys. For each: what happens (screen/panel/focus), and whether it works inside
> a text field. Mark anything that does nothing. Produce a table: context × key → action. Do not
> guess; "not observed" is a valid cell.

## Prompt 3 — voucher entry shape (accounting and item modes)

> With two ledgers (Cash, Rent) and two stock items (one with HSN/GST 18%), capture the full
> Payment, Receipt, Contra, Journal, Sales (accounting invoice), Sales (item invoice), Purchase,
> Credit Note, Debit Note and Stock Journal entry screens **before and after** filling required
> fields. For Sales, show the GST/party details section, the inventory table, bill-wise allocation,
> godown/batch columns, and the "Change Mode" toggle. Record which fields are mandatory, which are
> auto-filled, the acceptance keys, and the exact on-screen error text for: no party, no ledger,
> unbalanced entry, duplicate voucher number, invalid date, quantity zero. Capture the printed tax
> invoice and bill of supply as PDF.

## Prompt 4 — masters: exact fields and exports

> Capture screens and **XML exports** for: all masters (All Masters), ledgers only, groups only, stock
> items only, godowns only, voucher types. For each master type, list every field visible in the
> creation screen and its keyboard path. Then export with fictional data and include the XML. We
> specifically need the true element names for: ledger parent, opening balance, bill-wise settings,
> bank details, GST registration type/GSTIN/state, TDS/TCS, credit period/limit; stock item parent
> group, base/alternate unit, opening qty/rate/value, HSN, GST rate, reorder level, batches, MRP;
> group parent and nature. If an export is empty, say so and show the export dialog options used.

## Prompt 5 — vouchers export (the blocked M4 file)

> Export **Vouchers** for April 2026 as XML, once for all types and once per type, with the exact
> export dialog options. Include vouchers that exercise: two ledger lines; bill-wise allocation;
> cost centre allocation; inventory with godown and batch; GST with CGST/SGST/IGST lines; a credit
> note; a stock journal; a cancelled voucher; a post-dated voucher. Provide the XML files plus a
> table saying which voucher is which. Also export one report (Trial Balance) to XML. State the
> TallyPrime build number shown in Help → About.

## Prompt 6 — reports: layout, F12 options, drill-down

> For Trial Balance, Balance Sheet, Profit & Loss, Day Book, Ledger, Stock Summary, Cash/Bank Book,
> Group Summary, Sales Register and Purchase Register: capture the default screen at 1280×852, the
> F12 Configure panel with all options and defaults, and one drilled-down state (Enter on a row).
> Record column headers, alignment, negative/zero formatting, period header text, footer totals, and
> what Esc returns to. Note which reports have a "detailed"/"condensed" toggle and its key.

## Prompt 7 — Educational mode restrictions (verify, don't trust blogs)

> Use TallyPrime in Educational mode (no licence). Test and record: which voucher dates are accepted
> (try 1st, 2nd, 3rd, 15th, 30th, 31st for a month); whether report dates are silently changed; which
> menu items are disabled and their exact disabled tooltip/message; whether GST/e-invoice/e-way/
> banking/remote/WhatsApp options are visible but blocked, or absent entirely; whether TSS-only
> features show a licence prompt; whether edit log, user controls and TallyVault work; and whether
> the 7-day trial differs. Provide screenshots of each restriction and the exact message text.

## Prompt 8 — tiers, TSS and Server (commercial facts)

> From Tally's official pages/current datasheets (cite URLs and date), produce a table of what Silver,
> Gold, TSS and TallyPrime Server include, what TSS costs depend on (users/sites), which connected
> services are TSS-only, what happens when TSS lapses, and the licence terms for virtual
> desktops/RDP (TVU), cloud access and multi-site. Confirm or correct these claims from our research
> doc: Silver = one system/one user; Gold = many users on one LAN via a licence server; Server needed
> for high concurrency/monitor/access control; TSS first 12 months included with a new licence;
> TallyDrive 1 GB single-user/3 GB multi-user. Quote the source for each row.

## Prompt 9 — GST/e-invoice/banking offline capabilities

> Determine precisely what can be done **without** a Tally connected service: can TallyPrime generate
> GSTR-1 JSON for manual upload, GSTR-3B, GSTR-9, e-invoice JSON (and can it be signed outside Tally?),
> e-way bill JSON, bank payment files, and 2A/2B reconciliation from a manually downloaded file?
> For each: menu path, file format, screenshot of the generated file/dialog, and any licence/TSS
> requirement. If it cannot be done offline, say so plainly.

## Prompt 10 — printing and layout

> Capture print preview and PDF for a tax invoice, bill of supply, payment voucher, Day Book and
> Trial Balance. Record page size, margins, fonts, header/footer fields, logo placement, and the
> available print templates/options. Do not send Tally's proprietary layout files; we only need to
> see the rendered result and the configurable fields.

## Prompt 11 — data safety and backup

> Document (with screenshots) Backup/Restore, data path configuration, company split, and what the
> `.900` folder contains at a high level (file names only, no contents). Test: back up to a folder,
> restore under a new name, and report what changes. Also test opening the same company on a second
> machine from a copied folder and note any licence/activation prompts.

## Return format

One folder per prompt, `index.md` with: build number, steps, what was observed, what could not be
observed, file list. Screenshots as PNG at 1280×852, XML untouched, PDFs as printed. No real company
data, GSTINs, customer names or licence keys.

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
