# TradeBooks - Master Prompt v2 (48-hour MVP scope)

*Used after review of v1 on 18 Dec 2026. v1 (detailed specification) remains the long-term vision.*

## Role
Act as a senior Python developer, Indian Chartered Accountant (tax audit & accounting) and TallyPrime XML integration specialist.

## Objective
Build an offline Windows desktop application **TradeBooks** (Python 3.11+, PySide6) that converts Zerodha Console reports for FY 2025-26
into reconciled books of account, TallyPrime XML (inventory-enabled company), turnover and s.44AB working, draft non-corporate financial
statements with notes, and a Form 3CD clause working - for a share trader (HUF / individual / firm).

## Inputs (detect by content, not file name)
1. Tax P&L (11 sheets): trade-wise exits (Intraday, Short Term, Long Term, Buyback, F&O ...), segment summaries, charges by account head,
   other debits & credits, dividends, open positions, ledger balances.
2. Equity tradebook. 3. Funds ledger (opening / closing balance, settlements, margin memo lines, pay-in / payout).
4. Holdings as on 31 March (primary closing control) and a later snapshot (ignore for closing). 5. Contract notes (partial coverage).

## Accounting policy (decided by CA)
- Delivery trades = **BUSINESS - shares held as stock-in-trade** (not capital gains).
- Intraday equity = speculative business (s.43(5)); F&O on recognised exchange = non-speculative business.
- Closing stock = lower of cost or market, scrip-wise (option: cost). Dividends = other income in books, Other Sources in tax bridge.
- Charges (brokerage, STT, stamp, exchange, SEBI, IPFT, GST) expensed head-wise from Tax P&L; DP / AMC / pledge / interest from
  other debits & credits; SLB fees and broker journals missing in Tax P&L taken from the funds ledger.

## Must-have outputs
1. Scrip-wise trading account: opening (derived so gross profit ties to broker FIFO profit) + purchases + IPO / bonus additions - sales = closing.
2. Canonical double-entry journal; every voucher balanced; narration = source description as printed.
3. Broker reconciliation: book broker account vs Zerodha ledger, by settlement date, with itemised reconciling items - no plug.
4. Turnover: delivery sale value + intraday / F&O absolute differences (trade-wise and broker summary shown); s.44AB / s.44AD decision:
   REQUIRED / NOT REQUIRED / INDETERMINATE - CA REVIEW, with reasons and scenarios.
5. TB, P&L, Balance Sheet (NCE style), capital account, notes & policies (Word), Form 3CD working (Excel), PDF summary.
6. Tally XML: 01_Masters (unit, stock group, stock items with opening stock, ledgers with opening balances), 02_Vouchers (Purchase / Sales
   item invoices, Journal, Receipt, Payment, Stock Journal), manifest with counts, totals and import steps.

## Controls (must be visible on the dashboard)
BS agrees without plug; Dr = Cr; GP = broker realised delivery profit; intraday and F&O = Tax P&L summary; long-term trade-wise = summary;
broker reconciliation residual; contract-note coverage. Exceptions list for anything assumed or unexplained.

## Out of scope for MVP (list as future work)
Live Tally posting via HTTP, PDF contract-note parsing, other brokers, AIS / 26AS matching, bank statement matching, capital-gains mode.

## Privacy
Real broker files stay private. Provide an anonymiser; GitHub sample data must carry no name, PAN, UCC, address, bank account or reference numbers.

## Deliverables
Source, tests (pytest), Start_TradeBooks.bat, requirements.txt, sample data, sample outputs, README, user guide, screenshots, prompt log.
