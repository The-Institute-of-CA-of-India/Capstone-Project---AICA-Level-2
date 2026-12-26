# Feeding LedgerLens from TallyPrime

This follows Annexure G of the AICA Level 2 course document. Once TallyPrime is
connected to the Claude desktop app, the day book can be pulled out in plain
English and handed to the engine, which removes the manual export step.

> **Confidentiality.** Use the demonstration or practice company for the course and
> for the video. Do not connect a client's live company data to any AI tool while
> completing coursework.

## Part A: let the machine talk to TallyPrime

1. Open TallyPrime and open the company.
2. Press **F1 (Help)**, then **Settings**, then **Connectivity**, then
   **Client/Server Configuration**.
3. Set **TallyPrime acts as** to `Both`, **Enable ODBC** to `Yes`, and **Port** to
   `9000`.
4. Press **Ctrl + A** to save, choose **Yes** to restart TallyPrime, and open the
   company again.
5. Open Chrome and go to `http://localhost:9000`. The response
   `TallyPrime Server is Running` confirms it is ready.

If the page does not open, check that TallyPrime is running with the company
loaded. If another program already holds port 9000, use any other four digit port,
for example 9050, and use the same port in Part B.

## Part B: install the Tally MCP extension

1. Open the Claude desktop app, click your name at the bottom left, then
   **Settings**, then **Extensions**, then **Advanced settings**.
2. Under **Extension Developer**, click **Install Extension** and choose the
   `.mcpb` file the faculty shared on the batch WhatsApp group. Keep it in
   Downloads, and do not unzip or rename it.
3. Click **Install**. When it asks for the Tally port, enter `9000`, or whichever
   port was set in Part A. Make sure the extension shows as **Enabled**.
4. Start a new chat, click **+**, then **Connectors**, and check that
   **Tally Prime (AICA)** is switched on.

Double clicking the `.mcpb` file in Downloads opens the same install prompt.

## Part C: confirm it works

Ask in the chat:

> Show the trial balance of my company as on today.

Claude will ask for permission to use a Tally tool. Click **Allow**. Cross check
one or two figures against the same report inside TallyPrime before relying on it.

If Claude reports that it cannot reach Tally: confirm TallyPrime is open with the
company loaded, that `http://localhost:9000` responds, and that the extension is
enabled. Connection status and logs sit under **Settings**, then **Developer**.

## Part D: getting the day book into LedgerLens

Three ways, in order of how much setup each needs.

### 1. Export from TallyPrime by hand

**Gateway of Tally** → **Display More Reports** → **Account Books** → **Ledger**,
or **Day Book** for everything. Press **Alt + E** to export, choose **Excel** or
**CSV**, set the period to the full financial year, and save it into the project's
`data/` folder. Then:

```bash
PYTHONPATH=src python -m ledgerlens.cli \
  --ledger "data/daybook_fy2025_26.xlsx" \
  --trial-balance "data/trial_balance.csv" \
  --client "ABC Industries Private Limited"
```

The loader handles whichever column headings the export carries.

### 2. Ask Claude to pull it, once Tally MCP is connected

A prompt that works:

> From the company open in TallyPrime, list every voucher in the day book for
> 1 April 2025 to 31 March 2026. Give it as CSV with the columns date,
> voucher_no, voucher_type, ledger, party, debit, credit, narration. Use
> YYYY-MM-DD for the date. Do not summarise and do not round any figure.

Save the result as `data/daybook_fy2025_26.csv` and run the engine on it. On a
large company ask for it a quarter at a time, since a single year of vouchers can
be more than one reply will carry.

### 3. Read the ODBC port from Python

For an unattended monthly run, the n8n workflow in `automation/` can call a script
that posts a Tally XML request to the same port and writes the CSV itself. This
keeps the whole chain hands-off, and it is the route to take once the tool is in
regular use across a client base.

## Part E: the questions worth asking once Tally is connected

These complement the engine rather than repeat it. The engine is better at
scanning every voucher; the chat is better at a follow-up question on what the
engine has already flagged.

> Which bills are outstanding for more than 90 days, party wise, with the ageing
> bucket against each?

> Compare the monthly totals of the purchase ledger for this year against last
> year and tell me which months moved by more than twenty per cent.

> For the party Horizon Supply Agency, list every voucher in the year with its
> date, amount and narration.

> Show the GST summary for the third quarter and reconcile the output tax in the
> books against the tax on the sales ledger total.

Read `output/scrutiny_report.md` alongside this. The engine says which vouchers to
ask about, and the chat answers the question about them.
