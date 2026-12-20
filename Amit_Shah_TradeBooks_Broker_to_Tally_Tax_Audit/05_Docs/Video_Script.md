# Capstone video script (6-8 minutes, face + screen)
| Time | Show | Say |
|---|---|---|
| 0:00-0:40 | Face | Name, M.No., Batch 82 Jaipur. Problem: share-trader clients give Zerodha reports; we re-key hundreds of entries into Tally, reconcile the broker ledger by hand and work out F&O turnover for audit. |
| 0:40-1:20 | Excel catalogue | I checked 475 submitted capstones - none posts broker data to Tally. |
| 1:20-2:10 | App: Import | Load demo data (synthetic, Zerodha format); files detected by content. |
| 2:10-3:10 | Dashboard | Key figures; controls all tie to Zerodha (GP = broker FIFO profit, intraday and F&O tie); audit decision INDETERMINATE until cash % entered. |
| 3:10-3:40 | Settings | Enter cash 0% and "Never opted" - decision becomes NOT REQUIRED with reasons. |
| 3:40-4:40 | Broker recon | Book broker balance = Zerodha closing Rs 3,36,679.10; settlement-date reconciliation shows only charges. Mention: on real client data the same screen itemised an auction, IPOs and a split. |
| 4:40-5:40 | Export + Tally | Export; import 01_Masters and 02_Vouchers into TEST company; show Day Book, Stock Summary, Trial Balance. |
| 5:40-6:30 | Word / Excel | Financial statements, notes, Form 3CD working. |
| 6:30-7:30 | Face | How AI was used (prompt log, 8 corrections), limitations, disclaimer, future work. |


## Opening (0:00 - 0:30)
Let the opening page run for its full 30 seconds while narrating the six points shown in the "What this tool does" panel; then the main window opens.


## Financial statements and tax audit (v2.1)
- Step 7: show the Balance Sheet with note numbers, double-click Other expenses to open Note 18, show the capital account and the editable policies; switch to lakhs.
- Load the demo trial balance (sample_data/inputs/Demo_Inputs.xlsx) to show bank, loan, salary and audit fees flowing in; Balance Sheet still agrees.
- Step 8: computation, Form 3CB observations, Form 3CD clause 8 and 35(a), Annexure D ratios; export the complete pack to PDF and open the bookmarks.
- Open 06 workbook: change one trial-balance figure and show Notes, Balance Sheet, P&L, capital, Annex D and computation update by formula.
- Step 9: connect to TallyPrime (or the mock server), compare, post, then post again to show nothing is duplicated; pull the trial balance.
