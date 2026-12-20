# TradeBooks - User Guide

## 1. Install (Windows 10/11)
1. Install Python 3.11 or later from python.org (tick "Add Python to PATH").
2. Open the `02_Source_Code` folder and double-click **Start_TradeBooks.bat**. The first run creates `.venv` and installs the libraries (needs internet once).
3. To try immediately: `Start_TradeBooks.bat --demo` loads and processes the demo data.

## 2. Download reports from Zerodha Console (FY 1 Apr - 31 Mar)
| Report | Console path | Required |
|---|---|---|
| Tax P&L (all quarters) | Reports > Tax P&L > Download Excel | Yes |
| Tradebook - Equity | Reports > Tradebook > Equity | Yes |
| Ledger - Equity | Funds > Statement / Ledger | Yes |
| Holdings as on 31 March (current year) | Portfolio > Holdings > date 31-03 | Yes |
| Holdings as on 31 March (previous year) | Portfolio > Holdings > previous 31-03 | Recommended - gives exact opening stock |
| Contract notes | Reports > Contract notes (Excel) | Optional (coverage check) |

Keep originals in a private folder. Use `tools/anonymize_zerodha.py` before sharing any file.

## 3. Workflow in the app
1. **Import** - Add files / folder; check the "Detected as" column. Click **Process files**.
2. **Settings** - entity, valuation (LCM / cost), turnover method, cash receipts / payments %, s.44AD history, other turnover / income, Tally company, letterhead. Click **Apply**.
3. **Dashboard** - key figures, audit decision with reasons, control checks (PASS / REVIEW).
4. **Exceptions** - every assumption or unexplained item (opening stock derived, IPO / bonus, discrepant holdings, short delivery, reconciliation items).
5. **Workings** - scrip-wise trading account, purchases, sales, intraday, F&O, journal, TB, broker reconciliation, 3CD working, source data.
6. **Export** - choose folder > Export all outputs (01-06 files).
7. **Financial statements** - Balance Sheet, P&L, Notes 1-20, capital account; double-click a line to open its note; edit Note 1 and Note 2 (policies, notes) and save.
   For complete statements load the full trial balance: **Create input template** > fill Trial_Balance (all ledgers, debit +, credit -), Other_Sources, TDS, BF_Losses,
   Clause31 sheets, Previous_Year > **Load trial balance / inputs**. Without it the statements cover the broker books only. Export Word, PDF or Excel (formulas).
8. **Tax audit report** - draft computation, Form 3CB (tick observations, add your own), Form 3CD clauses 1-44 (double-click a reply to edit; edited replies turn yellow),
   Annexures A-E. **Complete pack - Word / PDF / Excel**. Enter CA details (firm, FRN, partner, M.No., place, date, UDIN) in step 2 and save them as default.
9. **Tally live** - in TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration > TallyPrime acts as = Both, Port 9000; open the company.
   In the app: host / port > **Test connection** > choose company > **Compare** > **Post missing masters and new vouchers** (confirmation asked) >
   after any manual change in Tally, **Pull trial balance and refresh statements**. Existing masters and vouchers are never altered; a second post creates nothing.
   To try it without Tally: `python tools/mock_tally.py 9000`.

## 4. Importing into TallyPrime
1. Create a **TEST company** (F11: Maintain accounts with inventory = Yes; Integrate accounts and inventory = Yes). Back up data.
2. Gateway of Tally > Import > **Masters** > `04_Tally_XML/01_Masters.xml`.
3. Gateway of Tally > Import > **Transactions** > `04_Tally_XML/02_Vouchers.xml`.
4. Compare Trial Balance and Stock Summary with `01_TradeBooks_Workings.xlsx` (Trial Balance, Trading A-c Scripwise). Tally values closing stock with its own method (stock items set to FIFO); the LCM write-down in the financial statements is a separate book adjustment.
5. Rename `Bank Account (Broker Payouts & Dividends)` to your actual bank ledger before import if required.

## 5. Output files
| File | Contents |
|---|---|
| 01_TradeBooks_Workings.xlsx | Dashboard, controls, exceptions, trading account, purchases, sales, IPO/bonus, intraday, F&O, turnover & 44AB, journal, TB, P&L, BS, broker reconciliation (3 sheets), charges, dividends, tax bridge & ITR map, Form 3CD working |
| 02_Financial_Statements_and_Notes.docx / .pdf | Balance Sheet, P&L, Notes 1-20 (ICAI non-corporate format), signature blocks |
| 03_Client_Summary.pdf | One-page summary, controls, top action points |
| 04_Tally_XML/ | 01_Masters.xml, 02_Vouchers.xml, Tally_Import_Manifest.json |
| 05_Tax_Audit_Report_3CB_3CD_Pack.docx / .pdf | Cover, computation (draft), Form 3CB, Form 3CD 1-44, Annexures A-E, statements and notes |
| 06_Financial_Statements_and_Audit_Workbook.xlsx | Formula-linked: TB, inventory, notes, Balance Sheet, P&L, capital, turnover & 44AB, computation, 3CB, 3CD, annexures, checks; unit cell on Cover |

## 6. Known limitations
Zerodha only; PDF contract notes, AIS / bank matching and capital-gains (investor) mode are future enhancements. The computation is a draft - finalise in the return software.
Opening stock is derived unless previous-year closing stock is supplied. Outputs are draft working papers for CA review.


## Opening page (v2.0.1)
The opening page plays a 3.5-second animation and then stays for 30 seconds with a "What this tool does" panel and a countdown, so viewers can read it. Click or press any key to continue earlier. Options: `--splash-seconds=10` to change the time, `--no-splash` to skip.


## Tally live - if requests time out
- TallyPrime answers one request at a time. Keep Tally at the **Gateway** (no report, voucher screen, Alter screen or message box open) while TradeBooks talks to it.
- Choose the right company in the list (with several companies open none is pre-selected).
- Large companies: increase **Wait up to** (default 120 s).
- Click **Diagnose connection**: each request is timed and the raw replies are saved in `Tally_Diagnostics_<date-time>` in the output folder - send that folder for support.
- **Keep statements in step with Tally** pulls the trial balance every few minutes; any entry passed or changed in Tally then shows in the Balance Sheet, P&L, notes and Form 3CD (steps 7 and 8), with a list of the ledgers that changed. Closing stock of shares still comes from the broker holdings statement.

## Note numbers
- **Auto** (default): Notes 1 and 2 are fixed; the rest are numbered 3, 4, 5 ... in Balance Sheet and then P&L order, only for lines that have figures.
- **Reference format**: fixed scheme 3, 4, 4A, 5 ... as in the reference audited report.
- To use your own number, double-click the Note No. cell in the Balance Sheet or Profit & Loss tab and type it; it changes in the notes, Word, PDF and Excel.
  **Renumber** clears typed numbers. A number used twice is flagged.

## Tally company with its own Profit & Loss A/c
Tally's Profit & Loss A/c (Primary) carries last year's profit plus this year's profit. TradeBooks adds its balance brought forward to the owners' capital account
and takes this year's profit from the income and expense ledgers, so nothing goes to suspense and profit is not counted twice.

## Demo 2 (turnover above Rs 10 crore)
Import step: **Load demo 2 (audit above Rs 10 crore)**, or run `Start_TradeBooks.bat --demo2`. Expected: turnover Rs 10,55,03,575.29, audit REQUIRED u/s 44AB(a),
net profit Rs 98,51,606.23, broker balance Rs 36,18,652.03, all controls PASS.
