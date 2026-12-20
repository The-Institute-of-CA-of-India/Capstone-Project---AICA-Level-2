# Prompt Log - TradeBooks (AICA Level 2 capstone)

AI tool used: **Claude (Anthropic)** - research of existing capstones, specification review, code generation, testing and documentation.
Prompts were given mostly in Hindi (voice); English summaries are recorded here with the AI response and the corrections made.

| # | Date / time (IST) | My prompt (summary) | AI response / output | Correction or decision |
|---|---|---|---|---|
| 1 | 18 Dec, 17:50 | Look at the AICA L2 GitHub repository, list projects already submitted (Excel) and suggest a unique idea from my practice; explain submission procedure. | Catalogued 475 project folders by domain; found crowded areas (GST 2B reco, practice management, PDF/redaction, Tally bank import); proposed 5 unique ideas + 2-day plan. | Asked for more ideas. |
| 2 | 18 Dec, 18:18 | Give more ideas. | 12 more ideas, each checked for overlap against all 475 projects. | Asked specifically for stock-market ideas. |
| 3 | 18 Dec, 18:28 | Any project on stock market - entries in Tally etc.? | Found **no** submitted project that posts broker data to Tally; proposed "TradeBooks" combining Tally posting, F&O audit desk and closing stock. | **Idea frozen: TradeBooks.** |
| 4 | 18 Dec, 19:09 | Here is my detailed master prompt (v1), Zerodha sample files and GitHub guide - check and give a roadmap. | Reviewed v1: strong but 2-3 weeks of scope; flagged that sample files carried real identifiers; ran control checks on real data (ledger ties, LTCG gap = buyback, turnover method differences); proposed MVP and timetable. | v1 kept as vision; v2 MVP prompt written. |
| 5 | 18 Dec, 19:20 | Delivery trades = **business**, not capital gains; **PySide6** desktop; Tally **with inventory**; remove client name and make raw demo data; give ZIP. | Built anonymiser, readers, engine, Tally XML, reports, GUI, tests. | Policy changed from investment to stock-in-trade. |

| 6 | 18 Dec, 20:21 | Make the demo files error-free but with all types of transactions; after import there were stock / broker / opening balance mismatches; opening differences should go to capital. | Built a synthetic generator (opening holdings, FIFO exits, ledger, contract notes for every date); engine now uses previous-year holdings as opening stock; Tally capital = broker opening + exported stock values. All controls pass; Tally FIFO simulation shows no negative stock. | Real anonymised files removed from public sample (privacy); kept for private testing. |

| 7 | 19 Dec, 11:38 | On a real client file: OFS purchases (BHEL, HINDZINC) must go through the broker, not bank; payment-gateway charges in the ledger are missing from Tax P&L 'Other Credits & Debits'; group Tax P&L charges and Other Credits & Debits separately in P&L; ask before changing. | AI traced the Rs 3,99,602.70 difference to OFS (Rs 3,99,995.84), OFS STT/stamp (Rs 414.49) and two same-day gateway charges (Rs 21.24); asked 4 questions (OFS cost, STT placement, buyback, Tally groups). | Chose: OFS at Tax P&L cost; STT separate; buyback as sale; Tally sub-groups. Broker now ties to Zerodha Rs 4,116.40. |

| 8 | 19 Dec, 16:01 | Real F&O trader file: opening / closing open-position entries, margin lines in Tally, net profit and closing stock wrong, formula-linked Excel, export on every filter, NCE financials, 3CD, computation, capital-gain and 44AD options, live Tally, new UI with animated opening page; first draft the prompt. | AI traced net profit to LCM write-down (Rs 33,13,508.45) and broker gap to F&O MTM on open positions (Rs 12,24,982 + Rs 1,29,333 = Rs 13,54,315 exactly); wrote Master Prompt v3 (Word) with acceptance tests; built stage 1. | Defaults: cost valuation, MTM deferred, margins line by line; stage 2 / 3 items kept as roadmap. |

| 9 | 19 Dec, 17:28-17:37 | Excel without formulas; no Balance Sheet / P&L or 3CD annexure steps (7, 8); audit report in Excel / PDF / Word with schedule numbers in the non-corporate format of the audited Client A file; live Tally with port not given; make a prompt. Then: still no Balance Sheet and other tabs. | AI confirmed the gap (66 formulas in 24 sheets; 0 in P&L / BS / 3CD), wrote Master Prompt v4 with decisions D1-D6, flagged clauses 8, 14(b), 35 and Note 2B 5 in the reference file, then built stage A. | Steps 7-9, Notes 1-20, 3CB / 3CD / annexures, formula workbook, Tally live with mock server; D2 (MTM policy) kept for stage B. |

## Iterations and fixes during the build (AI-found, verified against data)
1. **Intraday quantity overstated** - same-day buy/sell netting gave 58,057 shares vs 24,955 in Tax P&L (Zerodha classifies by product type). Fix: intraday taken from Tax P&L exits; delivery purchases = tradebook buys less intraday quantity.
2. **Missing purchases on 17-Nov-2025** - pandas `groupby` dropped trades with blank ISIN. Fix: `dropna=False`; broker difference fell from Rs 9.8 lakh to Rs 2.8 lakh.
3. **SLB lending fees and broker journals absent from Tax P&L** - posted from the funds ledger. Difference fell to Rs 1.97 lakh.
4. **Remaining difference itemised**: Rs 1,70,181 short-delivery / auction of IDEA on 24-06-2025 (no Tax P&L exit) and Rs 27,174 equity charges in Tax P&L above charges embedded in settlements. **Residual Rs 0.05.**
5. **IPO allotments** (LENSKART, TATACAP, LGEINDIA, ICICIAMC, VIKRAMSOLR, OSWALPUMPS) detected as shares acquired without tradebook purchase; **BEML split** first misread as IPO - fixed to nil-cost stock journal.
6. **Opening stock** not supplied - derived so that gross profit equals broker FIFO profit (control passes exactly: Rs 3,35,424.92); flagged for agreement with previous year audited stock.
7. **Audit decision** said REQUIRED when cash ratios were blank - corrected to INDETERMINATE - CA REVIEW (turnover Rs 1.76 crore lies between Rs 1 crore and Rs 10 crore).
8. Contract-note "IGST with nil brokerage" exception removed after confirming it is Zerodha's normal presentation; coverage control kept (25 notes for 68 trade dates).
9. **Tally opening balance difference** - stock items with value but nil quantity (rounding) are not accepted by Tally; their value is now excluded from the XML and capital is computed from the values actually exported.
10. **Opening stock supplied** - holdings as on 31-03-2025 now drive opening stock, with a scrip-wise control against the roll-forward.
11. **OFS routed through broker**, **count-based matching of ledger charges**, **ISIN matching of holdings**, **grouped charges**, **paise rounding ledger** (v1.2.0).
12. **v2.0 stage 1**: F&O open-position MTM entries, margin lines posted, cost / LCM toggle, units, new UI, export of filtered views (19 tests).
13. **v2.1**: duplicate voucher references (two lots of one scrip sold on the same day) would have produced the same Tally REMOTEID - found by the live-Tally round-trip test; references made unique.
14. **v2.1**: 'isin' read as the pandas method instead of the ISIN column in two new schedules - caught on the first PDF render and fixed.
