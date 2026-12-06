# Tally Insight – LAN dashboard for your Tally company

Tally Insight reads your company from Tally (TallyPrime or Tally.ERP 9) and serves a web dashboard on your office network. Anyone on the LAN can open it in a browser. Every figure drills down: report → group → ledger → voucher (journal entry).

## 1. One-time setup

**On the PC that runs Tally**
1. Open Tally and load the company.
2. Turn on Tally's connectivity (its built-in XML/HTTP server):
   - **TallyPrime:** F1 (Help) → Settings → Connectivity → Client/Server configuration → *TallyPrime is acting as* = **Both** (or Server), *Enable ODBC* = **Yes**, *Port* = **9000**. Restart Tally.
   - **Tally.ERP 9:** F12 (Configure) → Advanced Configuration → *Tally.ERP 9 is acting as* = **Both**, *Enable ODBC Server* = **Yes**, *Port* = **9000**. Restart Tally.

**On the PC that will host the dashboard (it can be the same PC)**
1. Install **Python 3.8 or later** from python.org (tick *Add Python to PATH*). Nothing else is needed: the app uses only Python's standard library.
2. Copy this folder anywhere, e.g. `D:\TallyInsight`.
3. Double-click **Start_Tally_Insight.bat**. The window shows the addresses, for example:
   ```
   On this PC : http://localhost:8765
   On the LAN : http://192.168.1.25:8765
   ```
4. To let other PCs on the LAN connect, run **Allow_LAN_Access_Run_As_Admin.bat** once (right-click → Run as administrator), or click *Allow* when Windows Firewall asks (Private network).

## 2. Load your data
1. Open the dashboard → **Load / Refresh data**.
2. Enter the Tally PC's address (`localhost` if it's the same PC, otherwise its IP, e.g. `192.168.1.10`) and port `9000`. Then click **Save & find companies**.
3. Pick the company and the period. Then click **Load from Tally**. The Day Book is read month by month and cached in `cache\`, so later visits open instantly even when Tally is closed. Click **Load from Tally** again whenever you want fresh figures.
4. No Tally handy? Click **Load sample company** to try every report.

> **How balances are built:** the app reads each ledger's opening balance from Tally and adds the vouchers, so every closing balance ties to the Day Book. Tick *Also read Tally closing balances to cross-check* to compare with Tally's own figures (slower on large companies); any mismatch appears under Insights.

> For accurate bill-wise ageing and the Balance Sheet, load from the date the books begin (or at least from the start of the financial year).

## 3. Reports (all drill down to the journal entry)
| Area | Reports |
|---|---|
| Overview | Dashboard (KPIs, monthly sales vs purchases, top debtors/creditors, high-priority findings), Insights & Exceptions |
| Books | Day Book (filter by date, voucher type, text, amount), Sales / Purchase / Receipt / Payment / Journal / Contra registers, Cash & Bank books, Voucher-type summary, All ledgers, Ledger statement with running balance and monthly summary |
| Financial statements | Trial Balance (group-wise / ledger-wise), Trading and Profit & Loss A/c (Tally T-format), Balance Sheet, Monthly P&L trend, Ratio analysis |
| Parties | Debtors analysis, Creditors analysis, Ageing (FIFO or bill-wise, as-on date, custom buckets) with party-level bill detail |
| Cost centres | Cost-centre summary (income, expenses, contribution, margin), cost centre → ledger → vouchers, Cost centre × Ledger matrix |

Every table can be sorted (click a header) and exported to CSV (Excel).

## 4. Automated insights
Debtors in credit · Creditors in debit · Expense ledgers in credit / income ledgers in debit · Negative cash balance (day-wise) · Cash payments over Rs 10,000 (Sec 40A(3)) · Cash receipts of Rs 2 lakh or more (Sec 269ST) · Possible duplicate vouchers · Duplicate voucher numbers · Gaps in voucher numbering · Sunday entries · Vouchers without narration · Journal vouchers touching cash/bank · Unbalanced vouchers · Suspense balances · Large round-sum journals · Large closing-week entries (cut-off) · Debtors over 180 days · Dormant party balances · Expenses without cost-centre allocation · Bank accounts in credit · Cancelled/optional vouchers excluded · Difference in opening balances.

## 5. Settings (`config.json`)
| Key | Default | Meaning |
|---|---|---|
| `tally_host` / `tally_port` | localhost / 9000 | Where Tally listens (also editable on the Load screen) |
| `listen_port` | 8765 | Port of the dashboard |
| `access_password` | "" | Set a password to require a login (any user name) – recommended because the dashboard shows financial data to anyone on the LAN |
| `tally_timeout_seconds` | 600 | Time allowed for each month of Day Book |
| `balance_timeout_seconds` | 120 | Time allowed per account group when reading closing balances; on timeout the app calculates the rest from opening balances + Day Book |

## 6. Notes
- Read-only: the app only **exports** from Tally; it never writes to your company.
- Cancelled, optional and post-dated vouchers are excluded from balances (listed under Insights).
- Closing balances come from Tally; opening balances for the period are derived from closing minus the period's movement, so the dashboard always agrees with Tally's closing figures.
- If the loaded period starts after the books begin, profits of earlier years are shown on the Balance Sheet as "Prior-period profit / difference in opening balances".
- Ageing is based on bill / transaction dates (Tally due dates are not used).
