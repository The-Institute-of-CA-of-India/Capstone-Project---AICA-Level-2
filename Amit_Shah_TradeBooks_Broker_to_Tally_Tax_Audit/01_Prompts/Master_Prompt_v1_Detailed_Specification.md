TradeBooks: Stock Market to Tally & Tax Audit Assistant

Detailed master development prompt and staged implementation plan

Prepared for CA Amit Shah, AICA Level 2, Batch 82, Jaipur
Target submission: 20 December 2026. Membership No.: [enter ICAI membership number].

How to use: Copy the master prompt (Sections 1–15) into Claude or another coding assistant, attach the broker samples privately, and ask it to complete Stage 1 first. Review the resulting mapping and assumptions before permitting code generation. Use the staged prompts and acceptance checklist at the end. This document is a specification, not a completed application or a concluded tax-audit opinion.

# MASTER PROMPT — copy from here

## 1. Role, objective and scope

Act as a senior Python software architect, Indian Chartered Accountant’s accounting-automation specialist, tax-audit domain analyst, data engineer and TallyPrime XML integration developer. Develop a production-minded, offline-first Windows desktop application named “TradeBooks: Stock Market to Tally & Tax Audit Assistant”, for my CA practice and the ICAI AICA Level 2 capstone. The application must convert broker statements into auditable books of account, independently reconciled schedules, financial statements and tax-audit working papers, with an optional controlled TallyPrime import.

Do not build a stock advisory, forecasting or order-placement platform. This is an accounting, reconciliation and compliance tool. Start with Zerodha FY 2025–26 (1 April 2025 to 31 March 2026; AY 2026–27); make year, broker and entity configuration extensible. Initial users are CAs, their staff and individual/HUF/partnership share traders and investors. Treat entities such as LLPs under their applicable separate financial reporting requirements.

* **Core deliverable:** A fully functional Python application, not merely pseudocode or a static dashboard; include setup script, source, tests, sample files, user guide and example output.
* **Accounting basis:** Track investments, business delivery stock, intraday speculative business, eligible non-speculative derivatives business, dividends and other income independently; provide configurable classifications subject to CA approval.
* **Controls:** Raw files are immutable, transactions are posted only once, every journal is balanced, every material output ties to evidence, and unexplained discrepancies are visibly reported. Never fabricate missing balances, trades, bank entries, closing valuation or tax conclusions.

## 2. Actual Zerodha sample formats and file mapping

Inspect the files supplied with the prompt using read-only parsing, including actual worksheet data when declared Excel dimensions are wrong. Use content detection and aliases rather than fixed filenames or hard-coded row positions. The following source mapping was observed in the supplied sample; client identifiers are intentionally masked. These are confidential reference formats, not public demo data.

| **Source pattern / observed structure** | **Primary purpose and mapping** |
| --- | --- |
| taxpnl-[CLIENT]-2025\_2026-Q1-Q4.xlsx 11 worksheets | Detailed realised exits, summary control totals, charges, dividends, other debits/credits, opening/closing positions and ledger balance checks. Never post both trade detail and P&L summary. |
| tradebook-[CLIENT]-EQ.xlsx Equity worksheet | Executed equity trades: Symbol, ISIN, Trade Date, Exchange, Segment, Series, Trade Type, Auction, Quantity, Price, Trade ID, Order ID, Order Execution Time. Anchor for trade events and FIFO. |
| [CLIENT]\_2025-04-01\_2026-03-31.xlsx 25 dated contract-note worksheets | Contract note/tax invoice: trade date, settlement date, order/trade IDs and times, instrument, side, quantity, exchange, gross and net rate, brokerage, settlement obligation, taxes and levies. Cross-check and supplement trade data. |
| ledger-[CLIENT] (1).xlsx Equity worksheet | Particulars, Posting Date, Cost Center, Voucher Type, Debit, Credit, Net Balance; opening and closing balances. Funds, daily settlements, charges and broker control reconciliation. |
| holdings-[CLIENT] 31032026.xlsx and holdings-[CLIENT].xlsx Equity, Mutual Funds, Combined | Two snapshots: 31 March 2026 (primary year-end control) and 5 May 2026 (later secondary check). ISIN, symbol, sector/type, available/discrepant/long-term/pledged quantities, average and previous closing prices, unrealised P&L. Combined is an alternative view, not additional holdings. |

Sample-specific warnings: the equity tradebook covers 68 distinct trade dates, whereas the contract-note workbook contains 25 dated tabs; do not assume complete contract-note coverage. The original holdings report is dated 5 May 2026; a second supplied report is explicitly dated 31 March 2026 and is the primary year-end holdings control. Treat the two as separate snapshots, not additive holdings. The tradebook provided is equity-only, while Tax P&L also has F&O exits. Require missing source evidence where needed; do not invent opening lots, derivatives executions, or price data.

## 3. Import engine and normalized data model

* **Tax P&L worksheets:** Detect Tradewise Exits from [date] with blocks Equity - Intraday, Equity - Short Term, Equity - Long Term, Equity - Buyback, Non Equity, Mutual Funds, F&O, Currency and Commodity. Equity exit fields include symbol/ISIN, entry/exit dates, quantity, buy/sell value, profit, holding period, FMV, taxable profit, turnover and itemised charges. Derivative exits have symbol, entry/exit dates, quantity, buy/sell value, profit, turnover and charges; handle differences in headers.
* **Segment summaries:** Read Equity and Non Equity, Mutual Funds, F&O, Currency, Commodity and their realised P&L, turnover breakdown and charges by account head. Handle empty sections, zero totals and repeated headers. Capture “Other Debits and Credits” (particulars, posting date, debit, credit), “Equity Dividends” (symbol, ISIN, ex-date, quantity, per-share and net amount), both Open Positions sheets (symbol, trade date, exchange, instrument type, open qty, avg price, previous close, unrealised profit) and Ledger Balances.
* **Additional inputs:** F&O tradebook and other segment tradebooks, prior-year closing holdings with lot dates/costs and positions, as-of 31 March demat confirmation to validate the supplied year-end holdings, valid year-end closing prices, bank statement, optional AIS/TIS/26AS and dividend statements, corporate actions, other income/expenses and existing Tally trial balance or ledger exports. Provide Excel/CSV templates for missing inputs. Contract-note PDF parsing and further brokers (Groww, Angel One) are future adapters, not claimed working unless tested.
* **Import workflow:** Select FY, client profile, upload multiple files, detect file type and period, show mapping preview and record counts, flag missing files/columns, offer manual mappings, preserve rejected rows with reasons. Allow repeat upload without creating duplicate events. Read all sheet rows even if incorrect XLSX dimensions report 1 x 1. Normalize dates, Indian number formats, parentheses/signs, currencies, ISIN/contract aliases and decimal precision. Explicitly distinguish missing, zero and blank.
* **Data schema:** Use SQLite with client, financial\_year, source\_file (SHA-256, report\_type, as\_of, version), raw\_row (sheet, row, raw data), instrument, raw\_trade, matched\_lot/exit, holdings\_snapshot, open\_position, corporate\_action, charge, settlement, broker\_ledger\_line, bank\_line, classification\_override, journal\_header/line, reconciliation\_match, valuation, tax\_rule/version, user\_input, and review/audit\_log tables. Establish foreign keys, unique IDs and source links. Use Decimal for monetary calculations and retain full internal precision.
* **Matching and precedence:** Prefer execution trade IDs/order IDs for actual trade events; use contract detail to validate price/settlement and charges; use trade-wise Tax P&L as realised matching evidence (and marked provisional derivative difference evidence if detailed history absent); summary Tax P&L is a reconciliation control only. Broker funds ledger drives settlement/funds movement evidence, not a duplicate trade posting. Match on date, instrument, exchange, side, quantity, trade ID, rate and amount; allow documented aggregated matching and tolerances. Distinguish an exact duplicate from valid multiple partial fills. Keep an exception list for conflicts and require reviewer approval.

## 4. Classification, FIFO and capital gains engine

* **Classification:** Capture intent and prior treatment at client/instrument/lot level (investment vs stock-in-trade; separate investment and trading portfolios). Broker “short term” or “long term” categories are useful evidence but not conclusive for income-head classification. Flag same-day trades, delivery, auction, off-market and derivative/physical settlement exceptions. Apply section 43(5) and recognised-exchange eligibility to distinguish speculative and non-speculative business. Never auto-classify all delivery as capital gains.
* **FIFO lot register:** Maintain opening lots and purchases with actual acquisition dates, quantities, ISIN and landed cost; match sales to available lots using applicable FIFO method chosen for tax/reporting. Preserve partial matches, position crossing, sell-before-buy shorts, multiple exchanges, opening disposals and unmatched oversells. Handle corporate actions only with documented ratios and allocation rules. Reconcile opening qty + buys + adjustments - sells to closing qty; segregate pledged, discrepant and available quantities without double-counting.
* **Capital gains:** Produce separate STCG/LTCG computation for investment lots, instrument tax category, date of transfer, holding period and acquisition cost, gross consideration, eligible acquisition/transfer expenses and gain/loss. Apply relevant FY/AY rules for sections 111A, 112, 112A, 50AA and other applicable categories, as well as grandfathering where eligible. Do not deduct STT in capital gains computation; keep a separate book-to-tax adjustment. Flag off-market, buyback, debt/MF, bonus/split/demerger, incomplete dates, FMV and evidence for manual review; use current notified rules, not a universal 12-month assumption.
* **Reports:** Give scrip/ISIN/lot-wise investment schedule, consolidated capital gain summary, Schedule CG/112A working paper and reconciliation with broker tax report, AIS/TIS and opening/closing investment registers. Any capital gain tax calculation is optional and provisional until taxpayer inputs, exemptions, loss sets and rates are verified.

## 5. Intraday, derivatives and turnover

Produce separate realised and unrealised accounting P&L, tax-adjusted P&L, and section 44AB turnover. Turnover for audit is a statutory working, not necessarily the financial-statement revenue or contract notional value. Implement the applicable final ICAI guidance and show the rule version and calculation for every matched trade or closed contract.

* **Speculative intraday:** Compute positive and negative closed-trade differences individually and sum their magnitudes for turnover. Preserve gross favourable differences, unfavourable differences and net result, then reconcile trade-wise and segment summary turnover; differences may arise from aggregation level.
* **Futures and options:** Derive contract identity (underlying, expiry, strike, CE/PE, exchange, type, lot size if needed), entry/exit values, actual squared-off quantity, favourable/unfavourable differences, exercise/expiry, reverse trades, futures daily MTM and physical settlement. Apply final ICAI guidance on option sale premium and related P&L without double counting; explicitly document the selected method and evidence. Do not count notional contract values as turnover. Keep open positions out of closed-trade turnover until actual closing under applicable guidance; account for them separately at year-end under approved accounting policy.
* **Business delivery trades:** Sales value of stock-in-trade is turnover, independently of gross margin; investment disposals are not business turnover. Segregate currency/commodity derivatives if supported, and evaluate legal treatment rather than assume all are eligible non-speculative.
* **P&L:** Gross realised profit/loss by segment less attributable charges and allowable business expenses; separate other expenses and income from external inputs, disallowances and timing adjustments. STT/CTT treatment depends on statutory conditions and income head; GST eligibility and ITC reversal are review items; do not automatically claim input tax credit. No deduction of the same charge twice. Reconcile to accounting P&L and Tax P&L separately.
* **Example test only:** For closed differences +Rs. 8,000 and -Rs. 5,000 under a verified difference-only treatment, turnover = Rs. 13,000 and gross realised profit = Rs. 3,000. Supply separate tests for premium, expiry/physical delivery, multiple partial closes, open position and MTM, with independently documented expected outcomes.

## 6. Audit applicability and ITR working papers

Build a versioned, editable rules engine for FY 2025–26 / AY 2026–27 under the Income-tax Act, 1961. Include a rule registry with statutory section, source URL, effective date, assumptions, version and manual-review reason. Do not silently use later-period provisions under the Income-tax Act, 2025; future tax-year support must have a separately verified configuration.

* **Section 44AB:** Aggregate turnover from all relevant businesses of the taxpayer, not solely this broker account. Test normal business threshold of Rs. 1 crore and enhanced Rs. 10 crore only where BOTH cash receipts and cash payments satisfy the respective not-more-than-5% conditions (including deemed cash where applicable). Ask for aggregate receipts/payments, payment methods, other business turnover, and entity particulars. Distinguish missing denominator, zero and evidence-backed ratio; never infer 100% digital from the broker files alone.
* **Section 44AD:** Test taxpayer residency and constitution, eligible business, ineligible activities/exclusions, turnover limit of Rs. 2 crore or Rs. 3 crore subject to the 5% cash-receipts condition, prescribed receipt mode/timing for 6% versus 8%, history of presumptive filings and opt-out/lockout under 44AD(4), total income and relevant basic-exemption condition. Include 44AB(e) and any other applicable audit trigger with legal basis. Do not automatically conclude audit applies merely because F&O is in loss or profit is below 6%/8%; do not force presumptive taxation. Show statutory scenario comparison and require CA review before final conclusion.
* **Decision output:** REQUIRED / NOT REQUIRED / INDETERMINATE – CA REVIEW. Show audit trigger, applicable section, turnover computation, threshold, cash-receipt/payment ratios, missing data, year and rule sources. Expose data sufficiency and alternate scenarios. Capture other business/professional activities and prior audit/44AD details to evaluate independent triggers and overall audit position; do not claim complete decision based on partial information.
* **ITR working:** For individual/HUF with business income, build ITR-3 preparation schedules (not portal upload) for balance sheet, P&L, BP, speculative/non-speculative business, CG/112A, OS, loss set-off/carry-forward and tax adjustments, mapped to the notified AY schema. Other entity types use the appropriate form. Separate capital losses, speculative losses and normal business losses; request prior losses, income, filing timing and eligibility. Provide working paper only, never file return or certify.
* **Books:** Provide section 44AA review status, records maintained and missing evidence, and a tax-computation bridge from net accounting profit to business taxable result. Every manually entered assumption must appear in the review report.

## 7. Double-entry accounting and Tally mapping

Use one canonical accounting journal, generated from approved source events. Each journal has date, FY, broker, segment, event ID, voucher type/number, reference, narration, debit and credit lines, posting status and evidence. Generate books, Excel reports and Tally XML from the same journal; no separate inconsistent posting engine.

* **Chart of accounts:** Map Bank, Broker Control (one ledger per broker/account; regroup asset or liability according to balance), Trade Settlement Receivable/Payable, Broker Margin/Collateral and Demat holdings; Investment ledgers, business share stock, purchase/sales or stock item inventory; realised investment gain/loss, speculative gain/loss, F&O gain/loss, premium/MTM/position accounts as appropriate; separate brokerage, STT, CTT, GST components, stamp duty, exchange charges, SEBI levy, IPFT, clearing/DP/other charges, interest, dividend receivable/income, capital/drawings, opening balances and other expenses.
* **Posting design:** Use transaction-specific entries with gross values and cost/charge policy. Examples below illustrate possible debit/credit logic; validate the actual Tally voucher type and signs against real exported voucher examples. Accounting postings are different from audit turnover and capital-gain tax calculations. Use clearing accounts when trade date, settlement date and bank date differ.

| **Event** | **Illustrative journal (Dr / Cr)** |
| --- | --- |
| Investment purchase | Dr Investment at approved acquisition cost; Cr Broker clearing/control. Separately allocate charges when not capitalised. |
| Investment sale | Dr Broker receivable/control for consideration; Cr Investment for matched cost; Cr realised gain or Dr realised loss; account for charges separately, not twice. |
| Stock-in-trade purchase / sale | Dr Purchases or Inventory / Cr Broker; Dr Broker / Cr Sales. For perpetual inventory also Dr Cost of goods sold / Cr Inventory as appropriate. |
| Intraday or derivative closure | Profit: Dr Broker control/settlement, Cr relevant realised gain; loss: Dr relevant loss, Cr Broker. Record premiums and MTM via designated clearing/position accounts per approved policy, avoiding repeat netting. |
| Broker funding / withdrawal | Pay-in: Dr Broker, Cr Bank; pay-out: Dr Bank, Cr Broker; match actual bank counterpart. Margin transfers are not trading expenses. |
| Broker charges | Dr separately mapped charge accounts or eligible investment cost; Cr Broker or clearing. Allocate from contract/ledger once; no duplicate net-of-charge arithmetic. |
| Dividend / other credits | Dr Bank or Dividend receivable, Cr Dividend income; reconcile receipt, TDS if any and entitlement. Use broker control only if actually routed through broker. |
| Year-end stock / position adjustment | Post only CA-approved valuation or closing stock/MTM journal under selected inventory policy, with opening reversals if appropriate. Do not create a second closing stock entry when inventory mode already derives the balance. |

Allow transaction-wise vouchers (default) and optional daily/segment consolidated journals with drill-down. Select inventory-enabled vs accounts-only Tally company: use compatible stock items, units and inventory allocations where enabled, or ledger-only journal with separate auditable lot register where not. Reject inconsistent configuration. Support opening balances from reviewed prior-year trial balance, client ledger mappings, counterparty and settlement references, proper narration, and manual approvals for adjustments. Never generate fictitious capital or balancing suspense solely to force a balance sheet to agree.

## 8. Broker, bank and Tally reconciliation

* **Broker fund reconciliation:** Import opening balance, individual ledger postings and closing balance; determine broker statement sign convention from actual running balances and test it. Match trades/settlements to contract note obligations, pay-ins/pay-outs to bank records, charges to contract invoices and other debits/credits to journal events. Verify opening plus net movements equals closing and compare to Tax P&L Ledger Balances and Tally canonical broker control. Explain due-to/from broker signs, pending settlements and margin/collateral; avoid treating pledged stock as extra assets.
* **Bank reconciliation:** With an actual bank statement, match dates, amounts, narration/UTR and allow one-to-many/many-to-one; distinguish timing, duplicate, unmatched, incorrect amount and unrecorded entries. Without bank evidence label records “broker-reported, bank unverified”. Allow manual reviewed matches with audit trail, never force a match.
* **Tally reconciliation:** Import existing ledger register or trial balance from exported Tally reports or read-only connector, compare opening, movement, closing, period and journal references. Show before/after reconciliation; export difference schedule with source evidence and ageing. Require resolution or authorized exception before final posting/financial statements. Keep unresolved and pending settlements visible.
* **Controls dashboard:** Include coverage dates per file, input counts, row rejects, matched/unmatched trades, missing contract dates, cost-basis gaps, holdings as-of date, unmatched ledger/bank/charges, closing qty and TB variance. Provide drill-down, download exceptions, configurable tolerances and CA review status. Distinguish blocking errors from warnings; no unsupported green “reconciled” status.

## 9. Year-end valuation and full financial statements

* **Closing stock:** Reconstruct 31 March positions from verified opening lots plus FY transactions and corporate actions. Use the supplied 31 March 2026 holdings snapshot as the primary closing-quantity and value control, and reconcile independently against FIFO lot movements. Use the 5 May 2026 snapshot only as a post-year-end control if April/May trade and corporate-action data are available; never substitute its quantity or price for 31 March. Verify whether the 31 March report’s Previous Closing Price is the correct market quote for the reporting date before using it; permit manual verified price upload with date and source. Value stock-in-trade per approved applicable policy (e.g. securities held as stock: cost or applicable net realisable/market value as required by accounting and tax rules, with correct unit/category basis). Keep book and ICDS/tax valuation separate; flag applicability and adjustments.
* **Investments:** Distinguish current and long-term investments, apply applicable accounting standards/policies (e.g., AS 13 where relevant) and any required impairment/diminution; do not blindly apply stock-in-trade valuation to investments. Show pledged/not pledged, quantity, cost, market/NRV separately and impairment if applicable. Derivative open positions and margins get their own approved accounting treatment and explanatory notes; do not use unrealised gain as realised profit or turnover.
* **Trial balance:** Full journal-based opening, debits, credits and closing by ledger; check debit = credit per voucher AND TB, movement and subsidiary schedules. Include opening trial balance, bank, capital/drawings, loans, assets, depreciation, liabilities, receivables, other income/expenses, tax provisions where applicable, and manual journals. A broker-only report cannot establish a complete entity balance sheet.
* **Financial statements:** Prepare draft Balance Sheet as at 31 March, Statement of Profit and Loss for the year, Trading Account if needed, capital/current account or partners’ accounts, schedules, notes and previous-year comparative column (if available). Show business and investment balances in appropriate headings, current/non-current or applicable classification, cash/bank, investments, inventories, broker assets/liabilities, derivatives, expenses and tax adjustments. Separate tax computation from book results.
* **Reporting format:** Use ICAI Guidance Note on Financial Statements of Non-Corporate Entities and the applicable Accounting Standards/entity level; capture legal form, turnover and reporting period. ICAI’s 31 March 2026 announcement phases application for periods beginning April 2025 for turnover exceeding Rs. 5 crore, and April 2026 for all covered entities; support voluntary format for smaller FY 2025–26 entities, with scope and applicable standards confirmed by CA. LLP format is separate. Do not state a template is mandatory for all FY 2025–26 entities.
* **Notes on accounts:** Entity and nature of business; basis of preparation; accounting policies and estimates; classification of delivery trades; FIFO/cost; inventory valuation and investments; derivatives/MTM/margin; revenue recognition; charges including STT/GST; dividend recognition; capital, pledged securities and collateral; broker/settlement balances and contingencies; related parties, taxes and disclosures as applicable. Generate editable draft notes with populated schedule references and placeholders for missing facts; no unverified assertion such as “no contingent liabilities” or “fully compliant”.
* **Readiness gate:** If any non-broker balances, comparative or opening lot evidence are missing, output a clearly marked partial trading statement and missing-input checklist—not a purported complete final financial statement. Require CA sign-off outside the software.

## 10. Form 3CD and audit documentation

Generate review-ready clause-wise working papers for the applicable notified Form 3CD for AY 2026–27; distinguish Form 3CA/3CB applicability. Keep a dynamic clause catalogue linked to the current form and guidance, not a blanket completed audit report. Do not assign “N/A”, “Nil”, “Yes” or “No” from absence of broker evidence.

* **Relevant working papers (verify latest clause text):** Nature of business and books maintained (clauses 10/11), method of accounting and ICDS (13), valuation/stock and deviations (14), income not credited (16), depreciation from full books (18), admissibility/disallowances including STT where appropriate and cash payments (21), specified persons (23), section 43B items (26), brought-forward losses (32), TDS/TCS (34), quantitative details where applicable (35), turnover/profit ratios (40), and expenditure breakup under GST registration status (44). Review other applicable clauses from full-entity facts (including sections 269SS/269T/269ST, where relevant) and allow additions. Verify exact clause mapping against AY form, amendments and ICAI guidance.
* **Clause table:** Clause/subclause; applicability and rationale; source/working reference; amounts and computation; evidence status; drafting note; pending query; reviewer decision. For example, turnover and margins link to segment working; quantity details link to FIFO/stock movement; valuation difference to book/tax computation; GST expense breakdown to invoices and ledger vendor status. Source-file absence is not proof of non-applicability.
* **Audit pack:** Cover with entity/FY/AY, audited vs unaudited status, files received, reconciliations, accounting policies, turnover details, 44AB/44AD decision sheet, P&L, TB, financial statements, tax adjustments, Form 3CD mapping, pending issues and sign-off checklist. Label all outputs “Draft working papers – subject to CA review”; never generate a signed audit opinion, UDIN or automated submission.

## 11. TallyPrime XML export and optional live posting

* **XML:** Generate separate 01\_Groups.xml, 02\_Ledgers.xml, 03\_Stock\_Masters.xml (when inventory enabled), 04\_Opening\_Balances.xml or approved opening journals, 05\_Vouchers.xml, plus 06\_Year\_End\_Adjustments.xml where appropriate. Do not create opening balance twice. Output native Tally XML ENVELOPE, HEADER/BODY, IMPORTDATA, TALLYMESSAGE, relevant master/ledger and voucher attributes, YYYYMMDD dates, escaped Unicode/XML and verified signed amount / ISDEEMEDPOSITIVE convention. Use official sample XML and export a representative voucher from actual installed TallyPrime version for compatibility.
* **Dry-run preview:** Validate chart mappings, required master/group/UOM/stock item existence, company, FY, date ranges, totals, signs, inventory allocation, voucher type, balanced journal and tax/charge duplication; render review table, user-editable map and exception log. Export-only remains fully operational without Tally.
* **Optional connector:** Configurable localhost HTTP/XML endpoint and Tally company selector, explicit connect/test/read-only check, existing-master and voucher reference lookup; no automatic posting on file upload. Have user back up books and select a TEST company first. Require explicit “Approve and Import” confirmation showing company, period, count, gross debits/credits and status. Import masters first, then vouchers in controlled batches. Do not modify unrelated books or silently delete/rewrite vouchers.
* **Idempotency and errors:** Stable externally referenced IDs from approved canonical events, export manifest with counts/checksum, batch log, mapped voucher IDs and duplicate check against target company and prior import batches. Re-import must skip confirmed IDs or require deliberate reversal/replacement under reviewer control. Parse Tally created/altered/deleted/ignored/errors and error details, log import result and compare against subsequently exported Tally ledger/TB. Report partial failure and resume only failed/unposted entries. Do not infer successful import just because XML was generated or HTTP returned success.
* **Acceptance:** Demonstrate balanced XML imported into a dummy Tally company, verify voucher counts and company-level TB/ledger extracts, broker balance and P&L against canonical model. If installed Tally is unavailable, label live import “not tested”; include reproducible steps and actual XML validation results only.

## 12. User interface and technology

* **Technology:** Target Windows 10/11 and Python 3.11+ (test supported version). Prefer PySide6 for a professional local desktop GUI, pandas/openpyxl for reading spreadsheet files, Decimal, SQLite, standard XML ElementTree or lxml for export, requests for authorized local Tally HTTP, openpyxl/xlsxwriter for Excel output, reportlab or equivalent for PDF, python-docx for editable notes/report, pytest for tests. Pin dependencies; provide venv installation and Windows Start\_TradeBooks.bat. No external AI API key needed to run calculations.
* **Screen flow:** New/Open Client & FY → Import Reports → Map/Validate → Classification & Opening Lots → Trade/Turnover/CG → Reconciliation → Closing Valuation → Books/Trial Balance → Financial Statements & 3CD → Tally Preview/Export → Final Reports. Include file chooser, progress, cancel, searchable/filterable tables, review overrides, drill-down source link, status, error list and exports. Keep edits auditable and never overwrite originals.
* **Dashboard:** Show source coverage and data-quality status first; then financial year, selected client, STCG, LTCG, speculative profit/loss and turnover, F&O profit/loss and turnover, business delivery turnover, total business turnover, dividend, charges, broker balance, reconciliation differences, audit decision and finalization readiness. Display figures with Indian currency formatting, distinguish book profit vs taxable profit, and label estimates.
* **Architecture:** Separate adapters, normalized models, matching/FIFO, accounting, reconciliation, tax/rule engine, valuations, reports, Tally, UI and tests. Keep calculation code pure and independently testable; UI must not contain accounting rules. Long jobs run off GUI thread and return safe progress. Add database migrations, transaction boundaries and structured error logs.
* **Security:** Offline by default; no upload/telemetry or real data in logs/screenshots. Keep client workspaces isolated; optional encrypted-at-rest data and backups as feasible, local file permissions, no credentials in code, .gitignore for logs, database, temp, private exports, key material and originals. Do not include broker IDs, PAN, addresses, bank details, actual securities/values or actual transactions in GitHub demo. Redact UI screens before any sharing. Disable live connector in demo unless user explicitly connects test company.

## 13. Output package and report layout

Export a client/FY-wise output folder with one Excel master workbook (formatted, readable, filterable and totals cross-referenced), editable financial statements and notes in Word/Excel, PDF report for review, and Tally XML. Include source detail, stable IDs, dates, references, footnotes and financial-year/rule-version labels; never expose confidential information in public demo outputs.

| **Deliverable** | **Minimum content** |
| --- | --- |
| 01\_Import\_and\_Exceptions.xlsx | Source manifest, mapping, row counts, missing data, duplicates, rejected rows and resolution. |
| 02\_Trade\_and\_Tax\_Workings.xlsx | All normalized trades, trade-wise exits, FIFO lots, delivery investments, STCG/LTCG, intraday, F&O, turnover, charges, dividend, business/tax profit bridge, audit applicability. |
| 03\_Accounting\_and\_Reconciliation.xlsx | Chart of accounts, vouchers, day book, broker ledger, bank matching, contract matching, TB and Tally recon; unresolved differences. |
| 04\_Year\_End\_Valuation.xlsx | Opening/closing lots, qty roll-forward, investment/stock valuation, year-end price evidence, positions and approved adjustment journals. |
| 05\_Financial\_Statements.docx / .xlsx / .pdf | Draft BS, P&L, supporting schedules, capital accounts, notes, accounting policies, comparatives if supplied and readiness flags. |
| 06\_Form\_3CD\_ITR\_Working.xlsx | Clause-wise working, missing facts, turnover, ICDS/tax adjustment, ITR mapping, loss set-off and review. |
| 07\_Client\_Summary.pdf | One-page summary: key book/tax amounts, audit decision and reasons, reconciled/unmatched items, data gaps and CA action. |
| 08\_Tally\_XML/ | Masters, opening/import vouchers, year-end vouchers if approved, preview, manifest, validation and import log. |

Allow export of an incomplete working pack clearly watermarked as draft; block final/ready status until mandatory reconciliation and approval gates pass. All output numbers must trace to journal, source file/worksheet/row, or explicit manual input.

## 14. Validation, testing and sample data

Create deterministic synthetic Zerodha-style Excel files with fictitious client identifiers and securities and a separately prepared expected-results workbook/manual calculation. Maintain headers, blocks and layout of real samples but invent all monetary amounts, dates within test FY, instrument labels, trade IDs, bank references and balances. Include no real PAN, account number, ARN, contact, broker code, holdings, transaction or original file. Generate dummy data programmatically (seed fixed), including opening bank/capital/broker and lot balances, closing prices and optional previous-year balances. Use only synthetic data in the repository.

* **Coverage tests:** Opening lot sold during FY; ST and LT investment, partial sell, bonus/split, delivery stock buy/sell, intraday gain/loss, F&O gain/loss and option premium/expiry and open position, dividend, charges, pledges, net settlement, pay-in/pay-out, other business expense, year-end valuation, bank and ledger reconciliation. Include other segments as zero/empty or explicitly supported examples.
* **Negative tests:** Incorrect Excel dimensions, renamed columns, date mismatches, repeated headers, duplicate upload, missing opening lot, stale holdings, missing contracts, missing price, unmatched broker line, only EQ tradebook with F&O P&L, conflicting classification, physical settlement, additional business turnover, missing cash ratios, 44AD opt-out, no bank/other TB, unbalanced journal, XML special characters, wrong FY/company, duplicate posting and partial Tally rejection.
* **Acceptance assertions:** All approved journals balance, quantity movement and cost basis agree, delivery capital gain and business turnover separated, derivative/intraday turnover verified at correct granularity, charges allocated exactly once, broker opening + movement = closing, bank matches and discrepancies explained, valuation date correct, trial balance and BS balance (without plug), P&L links to tax bridge, 3CD workings link to verified figures, repeat import creates no duplicate, missing data never produces false final or audit decision.
* **Test evidence:** Run pytest and show counts, independent expected vs actual comparison, export files and manual Tally test where available. Do not fabricate an execution result or screenshot. Include an evaluation demo with 5–8 genuine screenshots: upload/mapping, classification, tax turnover, reconciliation, closing stock, financial statements/3CD, voucher preview, actual test-company ledger where available.

## 15. Build strategy, scope gate and handoff

The submission deadline is 20 December 2026. Build the smallest defensible end-to-end working product first: private Zerodha-format ingest, trade-wise exits and basic classification, reconciled broker control and balanced journal with XML export, turnover/audit decision worksheet, FIFO/31 March valuation with missing-input controls, and draft TB/financials plus Form 3CD mapping. Do not claim speculative features are implemented. If time is limited, place live Tally connector, multi-broker/PDF parsing, AIS automation, advanced corporate actions and full entity finalization behind explicit “future enhancement / manual input” options. XML export and core accounting controls remain essential.

Before coding, present a requirement traceability matrix with feature, source input, logic, expected output, dependencies, test and implementation priority. Ask me only essential clarifications; propose defaults without silently inventing data. At each stage provide changed files, runnable instructions, test result, unresolved risks, and next step; maintain Prompt\_Log.md and CHANGELOG.md with actual prompts/corrections. Once I approve the mapping, write and run the implementation incrementally, fix errors, and deliver a complete project folder with source and sample output. Stop after Stage 1 initially and wait for my approval.

## END OF MASTER PROMPT

# References and rule verification register

Use authoritative, applicable final material; record source, access date and effective period in rules.json and documentation. Re-verify current notified rules on implementation; do not treat exposure drafts as binding. These sources were identified for the FY 2025–26 baseline and integration.

[Income Tax Department – Income Tax Forms FAQs](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/income-tax-forms) — AY 2026–27 existing Form 3CA/3CB/3CD and business audit thresholds; later tax year transition.

[Income Tax Department – Section 44AD](https://wm.incometaxindia.gov.in/w/section-44ad-31) — Presumptive eligibility, receipt conditions and opt-out provisions.

[ICAI – Guidance Note on Tax Audit (Revised 2025)](https://publication.icai.org/publication/994) — Use relevant final guidance, including para 5.11 and applicable later revisions for the period; verify the final text.

[ICAI – Financial Statements Applicability Announcement, 31 March 2026](https://www.icai.org/post/23950) — Phased applicability for non-corporate entities and LLPs.

[Income Tax Department – ITR for Individual Business/Profession, AY 2026–27](https://www.incometax.gov.in/iec/foportal/help/individual-business-profession) — ITR eligibility; verify notified form and schema.

[Zerodha – Tax P&L turnover calculation](https://support.zerodha.com/category/console/reports/taxation/articles/how-is-turnover-calculated-in-tax-p-l-and-how-do-i-know-if-i-need-an-audit) — Trade-wise vs segment summary differences; reconcile rather than assume equivalence.

[TallyHelp – Sample XML](https://help.tallysolutions.com/sample-xml/) — Master/voucher XML, balancing, date format, response and import evidence.

[TallyHelp – Integration overview](https://help.tallysolutions.com/getting-started-with-tally-integrations/) — Supported integration methods; local XML export/import and optional push/pull.

Attached private broker workbook structures and “Github Repository Upload Guide.pdf” informed the mapping and submission workflow. Never publish the private workbook files or this document version containing private file references without review.

# Follow-up prompts for staged implementation

Use each prompt in sequence after the previous stage is approved. Retain actual prompts, AI responses and corrections in the project Prompt\_Log.md. The master prompt remains the controlling specification.

## Stage 1 – Architecture and schema

Inspect the six broker workbooks privately, including both holdings snapshots. Return detected source types, all tab/block/header mappings, actual date coverage, missing fields, precedence rules, proposed database schema, rule registry, accounting approach, interface wireframe, project tree, requirement matrix and prioritized MVP. Identify exactly which reports cannot be finalized with the attached evidence. Stop for approval; do not implement yet.

## Stage 2 – Ingestion and dummy data

Implement isolated Zerodha adapters; parse reports into immutable raw rows plus normalized entities, source references, duplicates, rejects and mapping previews. Create fictional fixture generator that matches the detected layouts, including malformed inputs and independent expected totals. Run import tests and confirm no confidential data in fixtures.

## Stage 3 – Calculation and accounting

Implement matching, FIFO, investment classification, intraday/derivative turnover, tax-adjusted P&L, versioned 44AB/44AD decision rules, charges and balanced double-entry journals. Test all scenarios against independent expected values. Produce reconciliation and exception details, not only final totals. Stop if material rules need CA approval.

## Stage 4 – Financials and output

Implement source-linked ledger reconciliation, valuation, TB, draft non-corporate financials, notes, ITR/Form 3CD working papers and Excel/PDF/Word outputs. Implement Tally XML export with separate master/voucher files, dry-run and idempotency checks. Verify outputs, including handling missing data.

## Stage 5 – GUI & controlled Tally integration

Implement PySide6 wizard, dashboard, table search/filters, editable mapping, approvals, export and local test-company import option only if feasible. Separate read-only connection from explicit import. Run UI smoke tests, demonstrate actual test company import if accessible and confirm post-import ledger/TB.

## Stage 6 – Hardening and capstone package

Run unit/integration/regression tests, inspect output, fix discrepancies, document tested vs untested features and known limitations, create README, user guide, walkthrough script, synthetic samples, screenshot checklist and submission folder. Add .gitignore, pinned requirements and startup script. Check repository for client data/secrets and avoid actual upload until I approve the reviewed pack.

# AICA Level 2 submission checklist

Prepare one folder: AICA-L2-B82-Jaipur-CA-Amit-Shah-TradeBooks. Confirm submission deadline and repository with the batch coordinator. Use only dummy inputs and generated dummy outputs in the public folder.

| **Path** | **Expected contents** |
| --- | --- |
| README.md | Title, CA Amit Shah, membership no. placeholder, Batch 82 Jaipur; problem, features, setup/run, examples, screenshots, AI tools actually used, test results, limitations, video link, privacy and disclaimer. |
| 01\_Prompts/ | Master\_Prompt.md, Prompt\_Log.md, corrections/iteration and rule decisions. |
| 02\_Source\_Code/ | app.py or entrypoint, modules/, tests/, requirements.txt, Start\_TradeBooks.bat, .gitignore, dummy generator; no virtual environment, DB, secret or private file. |
| 03\_Sample\_Data/ | Synthetic Zerodha-style input reports, templates, expected results and description. |
| 04\_Outputs/ | Synthetic Excel/PDF/Word working papers, XML and genuine validation logs. |
| 05\_Docs/ | User\_Guide.pdf or .docx, Project\_Report.pdf or .docx, test evidence, architecture and demo script. |
| screenshots/ | 5–8 genuine redacted screenshots of the dummy project workflow. |

## Video and upload sequence

1. Record 5–8 minutes with face visible and screen-sharing: problem, dummy input, validation, FIFO/turnover, audit decision, reconciliation, XML/Tally test, financials, AI iterations and limitations. Upload unlisted YouTube or shareable Drive MP4; test incognito and link in README.
2. Run demo, remove inner .git, files over 100 MB, secrets and real data. Sync your fork (github.com/fcaamitshah-creator/AICA-Level-2-Projects). Add file → Upload files; drag entire folder. Commit: “Add CA Amit Shah - TradeBooks (AICA L2 B82)”. For many files, clone your fork and stage only the project folder.
3. Contribute → Open pull request. Check base aiinicai/AICA-Level-2-Projects (main) ← head fcaamitshah-creator/AICA-Level-2-Projects (main), subject to confirmation. Title: “Add AICA L2 B82 Jaipur - CA Amit Shah - TradeBooks”. Describe import, XML, turnover/audit, financials and dummy evidence. Verify merge status.
4. Guide target: aiinicai/AICA-Level-2-Projects; handbook target: The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2. Confirm with coordinator. Submit verified project/PR and video links via forms.gle/cucnBGn34bVHFaxt9; retain acknowledgement.

## Suggested README disclaimer

“TradeBooks is an AICA Level 2 accounting-automation prototype, not a SEBI-registered investment advisory service. It gives no investment recommendations and executes no market orders. Outputs are draft working papers subject to independent CA review; verify data, rules, classifications, computations and Tally vouchers before reliance or import. It does not replace audit or statutory filings. Public examples are synthetic; never upload confidential client data.”

Confirm membership number; missing opening lots, F&O executions, verified prices, bank/TB, 44AD history and cash ratios; TallyPrime version, inventory mode/test company, accounting policy and target repository.
