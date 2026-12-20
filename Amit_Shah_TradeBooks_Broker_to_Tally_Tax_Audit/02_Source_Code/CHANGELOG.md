# Changelog
## v1.0.0 - 18-19 Dec 2026 (AICA L2 capstone build)
- Zerodha readers with content-based detection (Tax P&L, tradebook, funds ledger, holdings, contract notes); reads sheets with wrong declared dimensions.
- Policy: delivery = business stock-in-trade; intraday = speculative; F&O = non-speculative.
- Inventory roll-forward per scrip; opening stock derived so that gross profit ties exactly to broker FIFO profit; IPO / bonus / split detection.
- Canonical double-entry journal (431 vouchers on demo data); every voucher balance-checked.
- Broker ledger reconciliation by settlement date with itemised reconciling items (residual Rs 0.05 on demo data).
- Turnover (trade-wise and broker summary), s.44AB / s.44AD decision aid with REQUIRED / NOT REQUIRED / INDETERMINATE.
- Outputs: Excel workings (25 sheets incl. Form 3CD working), Word financial statements & notes (NCE style), PDF client summary, TallyPrime XML (inventory-enabled masters + vouchers + manifest).
- PySide6 desktop app; anonymiser tool for broker files; 13 automated tests.
### Corrections made during build (see Prompt_Log.md)
- Same-day buy/sell netting overstated intraday (58,057 vs 24,955 shares) -> intraday now taken from Tax P&L exits.
- Trades with blank ISIN were dropped by pandas groupby -> fixed (dropna=False).
- SLB lending settlements and broker journals not in Tax P&L were missing -> now posted from the funds ledger.
- Split / bonus (e.g. BEML) was misread as IPO -> nil-cost stock journal.
- Audit decision returned REQUIRED when cash ratios were unknown -> now INDETERMINATE - CA REVIEW.

## v1.1.0 - 18 Dec 2026 (evening)
- Synthetic, fully consistent Zerodha-format demo data generator (`tools/make_demo_data.py`).
- Opening stock taken from previous-year 31 March holdings when supplied, with scrip-wise control.
- Tally masters: capital opening = broker opening + stock values actually exported (no opening difference in Tally).
- New tests: demo error-free, opening supplied, Tally FIFO stock never negative and equals holdings cost (16 tests).

## v1.2.0 - 19 Dec 2026
- OFS purchases (ledger "Net settlement for ofs-<SCRIP>") are now booked against the broker account at Tax P&L cost, not bank; the STT / stamp in the OFS settlement stays in Tax P&L charges.
- Broker-ledger charges missing from Tax P&L (e.g. two payment-gateway charges on the same day) are matched line by line (count-based) and posted from the ledger.
- Holdings matched to trades by ISIN (e.g. JIOFIN-BL = JIOFIN).
- Long-term control compares like with like; buyback profit shown separately.
- P&L charges grouped: STT separately; "Transaction Charges - Contract Note" (Tax P&L heads); "Other Broker Charges - Ledger" (Other Credits & Debits). Both created as Tally sub-groups under Indirect Expenses.
- Paise rounding (broker ledger keeps 4 decimals) posted to "Rounding Off - Broker Paise" when below Rs 1, so the Tally broker balance equals the Zerodha closing balance.

## v2.0.0 (stage 1) - 19 Dec 2026
- New interface: animated splash screen (mark draws itself, title, tagline, credit), navy icon sidebar with step ticks and client progress card,
  professional dashboard (flow picture, KPI cards with icons, rupees / lakhs / crores selector, closing-stock valuation toggle, colour-coded audit banner,
  Balance Sheet and P&L summary, control checks).
- Closing stock default = cost (FIFO / broker average); lower of cost or market selectable; profit impact shown.
- F&O open positions: opening entry on 1 April (MTM settled last year) and closing entry on 31 March (MTM settled on contracts still open) -
  broker ledger now ties exactly (Client A file: Rs 36,18,652.03).
- Broker margin block / release lines (F&O span / exposure, MTF maintenance) posted to Tally line by line with narration as printed;
  "Margin Blocked with Broker (F&O / MTF)" shown under current assets.
- MTF initial-margin settlement lines matched with equity settlements in the date-wise reconciliation.
- Export of every Workings / Exceptions view (with current filter) to Excel, Word and PDF: title, client, filter, borders, header / footer, page numbers, totals.
- Exceptions sorted by severity with full-row colour and legend; exception counts on the Excel dashboard.
- Demo data v2: F&O loss, open F&O positions on 1 April and 31 March, SLB lending income, margin lines, two scrips below cost.
- 19 automated tests.

## v2.0.1 - 19 Dec 2026
- Opening page now stays on screen for 30 seconds (animation 3.5 s, then a "What this tool does" panel and a countdown) so an audience can read it.
  Click or press any key to continue earlier; `--splash-seconds=N` changes the time; `--no-splash` skips it.

## v2.1.0 - 19 Dec 2026 (pending-items prompt, stage A)
- New step 7 **Financial statements**: Balance Sheet, Statement of Profit and Loss, Notes 1-20 numbered as in the audited reference format
  (Note 3 owners' capital account in T-format, 8(a) scrip-wise stock, 18(a) contract-note charges, 18(b) broker ledger charges, 20 turnover),
  editable accounting policies and notes saved per client; Word, PDF and formula-linked Excel; rupees / lakhs / crores.
- New step 8 **Tax audit report**: cover page, draft computation of income (s.115BAC slabs AY 2026-27, rebate u/s 87A with marginal relief,
  set-off of current and brought-forward losses), Form 3CB with observation library, Form 3CD clauses 1-44 (replies editable), Annexures A-E;
  one combined Word / PDF pack (PDF with bookmarks, page x of y) and Excel.
- New step 9 **Tally live**: host / port (default 9000), test connection, list companies, compare masters (name and ISIN alias), create only missing
  masters, post only new vouchers, pull trial balance and refresh steps 7-8 after manual edits in Tally. Nothing is altered or deleted in Tally.
- Full trial balance input: Excel input template (trial balance, other sources, TDS, brought-forward losses, clause 31 loans, previous year)
  or live pull from TallyPrime; without it, statements cover the broker books only (shown as a warning).
- 06_Financial_Statements_and_Audit_Workbook.xlsx: TB (data) -> Notes (SUMIFS) -> Balance Sheet / P&L -> Capital -> Annex D -> Computation, all formulas;
  turnover by SUMPRODUCT(ABS()) on trade-wise exits; Check sheet. Recalculation: 0 formula errors.
- Settings: CA / auditor and assessee details cards, letterhead file picker, Indian number format inputs without spin arrows, labels no longer cut.
- Fix: duplicate voucher references (same scrip sold from short- and long-term lots on one day) made unique, so Tally REMOTEIDs never collide.
- Demo inputs (sample_data/inputs): complete fictitious trial balance with bank, cash, loan, salary, audit fees and drawings, plus CA profile.
- Mock TallyPrime server (tools/mock_tally.py) for tests and demonstrations; 27 automated tests.

## v2.1.1 - 19 Dec 2026 (Tally live fixes after first real-Tally test)
- Tally requests now run in the background: the window stays usable, buttons are disabled while a request runs, and every step is logged with its time and size.
- Wait time is adjustable (default 120 s, was 20 s); a time-out now says which request had no reply and what to do (Tally at Gateway, no open report or message box).
- Blank company name no longer appears in the company list; with several companies open none is pre-selected, so the right one must be chosen.
- Trial balance pull: opening = balance on 31 March of the previous year (correct for Tally companies holding several years); closing = balance on 31 March.
- Duplicate check also matches the Tally GUID (Tally stores the posted REMOTEID as GUID).
- "Keep statements in step with Tally": pulls the trial balance every N minutes and lists the ledgers that changed; steps 7 and 8 refresh automatically.
- "Diagnose connection": times each request separately and saves the raw replies in a Tally_Diagnostics folder.

## v2.1.2 - 19 Dec 2026 (after pulling a real Tally company)
- Tally's "Profit & Loss A/c" (Primary) no longer goes to suspense: its balance b/f is added to the owners' capital account and its current-year movement is
  ignored (this year's profit comes from the income and expense ledgers), so profit is not counted twice and the Balance Sheet agrees. An information line shows
  Tally's own profit next to TradeBooks' figure.
- "Bank Account (Broker Payouts & Dividends)" is treated as funds introduced / withdrawn in the capital account whenever the bank is not part of these books,
  also when figures come from Tally or the Excel template (it was shown as short-term borrowings).
- Note numbering: Auto (default) numbers 3, 4, 5 ... in Balance Sheet then P&L order, only for lines with figures; sub-schedules follow the parent (e.g. 11(a));
  Reference format keeps 3, 4, 4A, 5 ...; any note number can be typed in the Note No. column of the Balance Sheet / P&L and flows to the notes, Word, PDF,
  Excel and the notes list; Renumber clears typed numbers; duplicate numbers are flagged; saved per client.
- Amount columns widened so totals are not cut. 30 automated tests.

## v2.1.3 - 20 Dec 2026 (Tally import exception "Name or alias of the master is the same as in another master")
- Holdings lines without an ISIN (rights entitlements such as LLOYDSE-RE / RSWM-RE, and the 'Others' lines that show an ISIN as the symbol)
  were given the alias "nan"; Tally rejected the second and later items as duplicates. Blank ISINs now give no alias.
- Stock items with no quantity or value in the year (lines with only a discrepant quantity in the holdings statement) are no longer created.
- An alias is dropped if it equals another item's name (e.g. TMCVL's ISIN INE1TAE01010 also listed as a separate holdings line), so every
  name and alias in 01_Masters.xml is unique. Live Tally matching ignores such aliases too. 31 automated tests.
