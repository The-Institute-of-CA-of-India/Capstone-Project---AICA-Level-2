# InsureGuard MCP server

An MCP server that lets Claude (Claude Desktop, Claude Code or any MCP client) answer questions about the InsureGuard insurance programme. It is built with the official MCP Python SDK (`mcp` 2.x, `MCPServer`) and runs locally over stdio.

**All seven tools are read-only.** They only select from Supabase and never write. Each is marked `readOnlyHint: true` for the client. All data is synthetic.

| Tool | Arguments | Returns |
| --- | --- | --- |
| `get_expiring_policies` | `days` (1–730) | Active policies ending within `days` of the as-at date, soonest first. Each has days left, RAG (red ≤30, amber ≤60, yellow ≤90, green), lead insurer, broker, latest premium and renewal checklist progress (e.g. `4/6`). |
| `get_claim_status` | `claim_no`, e.g. `CLM/2025-26/OFF/006` | Status, dates, days to intimate (delayed if over 7), cause, location, surveyor, reserve, paid, outstanding, incurred, payments, and days open for an open claim. For a **draft** claim: estimated loss and days to the insurer notification deadline. |
| `premium_trend` | `policy_class` (name like `Marine Cargo` or code like `MC`), `years` (1–10) | Premium, sum insured, rate on sum insured and deductible per financial year. Also year-on-year change, total change and CAGR. |
| `claims_summary` | `from_fy`, `to_fy`, e.g. `FY2021-22`, `FY2025-26` | Totals (count, open, paid, outstanding, incurred, delayed intimations, loss ratio, largest loss), and breakdowns by FY (with loss ratio where premium exists), class and status. Draft claims are reported separately, not counted. |
| `analyse_policy_gap` | `policy_id`: a UUID or a policy number like `IG/OFF/2025-26/0001` | Reads the **latest** `policy_analyses` row and lists gaps, most serious first. Each gap comes with its source clause and page. Also returns sub-limits and exclusions. |
| `list_claims` | all optional: `status` (`open`, `closed`, `all`), `delayed_only`, `sort_by` (`incurred`, `date_of_loss`, `days_to_intimate`), `from_fy`, `to_fy`, `policy_class`, `limit` (1–25, default 10) | Individual claims, filtered and sorted: for example the largest open claims, or claims intimated late (more than 7 days after the loss). Returns up to `limit` rows, plus how many match and their total incurred. Drafts are left out. |
| `compare_premium_rates` | `years` (1–10) | Every class at once: rate on sum insured (premium ÷ sum insured) in the latest FY against `years` years earlier, with the rate, premium and sum insured change in percent. Highest rate increase first. |

`analyse_policy_gap` checks for:
- an unverified analysis;
- quotes not found in the wording;
- sum insured, deductible or period differing from the register;
- a missing or short (14 days or fewer) claim notification period;
- a notification period different from the register's;
- a sub-limit larger than the sum insured.

### Conventions
These match the web app and `db/checks.sql`.
- **Amounts:** money is in INR crore, in fields ending `_cr` (1 Cr = 1,00,00,000 rupees). Sentences use `INR 6.50 Cr`, lakh below 1 crore, and rupees below 1 lakh.
- **Financial year:** 1 April to 31 March, written `FY2024-25`. A claim belongs to the FY of its date of loss. `claims_summary` also accepts `2024-25`.
- **Claim figures:** outstanding = max(reserve − paid, 0) and incurred = paid + outstanding. Only losses up to the as-at date are counted.
- **As-at date:** "days left" and claim ages are measured to `as_of`, which is in every answer. It comes from `INSUREGUARD_AS_OF` (the same setting the web app uses: `2026-03-31` for the seed snapshot), or today in India if it isn't set.

### Errors
- **Invalid input** returns a tool error that says how to fix it, for example *"from_fy (FY2025-26) is after to_fy (FY2021-22). Put the earlier year first."*
- **Not found is not an error.** An unknown claim, class or policy returns `{"found": false, ...}`, with similar claim numbers, the list of classes, or similar policy numbers.
- **Database unreachable or Supabase not configured** returns a tool error with the reason. The keys are never shown.

## Setup

Needs Python 3.10 or later. In PowerShell, from the repo root:

```powershell
cd services\mcp-server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The server reads the **repo-root `.env`**, the same file the AI API uses:

| Variable | Purpose |
| --- | --- |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Database access. The key stays inside this local process, and the tools only read. |
| `INSUREGUARD_AS_OF` | Optional as-at date, e.g. `2026-03-31`. Also read from `apps/web/.env.local`. |

Run the tests. They use the seed data in memory, so they need no keys or network:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Connect it to a client

The server is started by the client: you don't start it yourself. Use the full paths for your machine. On this machine they are:

- Python: `C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\.venv\Scripts\python.exe`
- Launcher: `C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\run_server.py`

`run_server.py` works from any working directory.

### Claude Desktop
1. In Claude Desktop, open **Settings → Developer → Edit Config**. This opens `%APPDATA%\Claude\claude_desktop_config.json`.
2. Add the server inside `"mcpServers"`. In JSON, every backslash is doubled:
   ```json
   {
     "mcpServers": {
       "insureguard": {
         "command": "C:\\Users\\ANSHITA GARG\\Desktop\\Capstone Project\\InsureGuard\\services\\mcp-server\\.venv\\Scripts\\python.exe",
         "args": ["C:\\Users\\ANSHITA GARG\\Desktop\\Capstone Project\\InsureGuard\\services\\mcp-server\\run_server.py"]
       }
     }
   }
   ```
   If the file already has other servers, add `"insureguard": {...}` next to them.
3. Save the file and **quit Claude Desktop completely**: right-click its tray icon and choose **Quit**. Then open it again.
4. In a new chat, open the **tools / connectors** menu (the slider icon in the message box). **insureguard** should be listed with seven tools.
5. Ask one of the example questions below. Claude asks permission the first time it uses each tool.

### Claude Code
From the repo root:

```powershell
claude mcp add insureguard -- "C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\.venv\Scripts\python.exe" "C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\run_server.py"
```

Then run `claude mcp list` to check it shows **insureguard: connected**. In a session, `/mcp` lists its tools.

### MCP Inspector (to try the tools by hand)

```powershell
npx.cmd @modelcontextprotocol/inspector "C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\.venv\Scripts\python.exe" "C:\Users\ANSHITA GARG\Desktop\Capstone Project\InsureGuard\services\mcp-server\run_server.py"
```

It opens a browser page. Click **Connect**, then **Tools → List Tools**, pick a tool, fill in the arguments and click **Run Tool**.

### If it doesn't connect
- **The server doesn't appear in Claude Desktop:** check the JSON. Every `\` must be `\\`, and there must be no trailing commas. Then quit Claude Desktop from the tray icon and reopen it. Its logs are in `%APPDATA%\Claude\logs\mcp-server-insureguard.log`.
- **A tool returns "Supabase is not configured":** fill in `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in the repo-root `.env`.
- **A tool returns "Could not read … from Supabase":** check the internet connection and that the Supabase project is not paused.

## Five example questions

Ask these in Claude with the server connected. The results shown are from a live run on the seed data, as at 31 Mar 2026.

1. **"Which policies expire in the next 120 days, and how far along is each renewal?"**
   - Tool: `get_expiring_policies(days=120)`.
   - Result: 9 policies (eight end on 31 Mar 2026, plus Marine Hull on 30 Jun 2026), with ₹164.62 Cr of current premium, and checklist progress such as `6/6`.
2. **"What is the status of claim CLM/2025-26/OFF/006?"**
   - Tool: `get_claim_status`.
   - Result: under survey, incurred ₹377.61 Cr, the largest loss in the programme.
   - A mistyped number such as `CLM/2025-26/OFF/099` returns `found: false` with similar numbers.
3. **"How has Offshore Property premium moved over the last five years?"**
   - Tool: `premium_trend(policy_class="Offshore Property/OEE", years=5)`.
   - Result: ₹50.40 Cr in FY2021-22 to ₹69.85 Cr in FY2025-26, up 38.6%, a CAGR of 8.5%.
4. **"Summarise claims from FY2021-22 to FY2025-26. Which year had the worst loss ratio?"**
   - Tool: `claims_summary`.
   - Result: 64 claims, ₹852.39 Cr incurred, overall loss ratio 83.5%. FY2025-26 is the worst at 189.5%. One draft claim (₹6.50 Cr estimated) is reported separately.
5. **"Are there any gaps between the Motor policy wording and our register?"**
   - Tool: `analyse_policy_gap(policy_id="IG/MOT/2025-26/0010")`.
   - Result: 3 High gaps, because the latest analysis on that policy is a test run of the *property* sample wording, so the sum insured, deductible and period all differ from the register. Plus an unverified-analysis warning and a notification period of 30 days in the wording against 7 days in the register. Each finding cites its clause and page.

### Two more questions (the list tools)

These are also the /assistant page's starter questions. The tools are the same as the web app's (`apps/web/lib/assistant/tools.ts`), and both give identical results on the seed data.

6. **"What are our largest open claims, and which were intimated late?"**
   - Tools: `list_claims(status="open")` and `list_claims(delayed_only=true, sort_by="days_to_intimate")`.
   - Result: 10 open claims, ₹837.30 Cr incurred; the largest is CLM/2025-26/OFF/006 at ₹377.61 Cr. Across all claims, 21 were intimated late; the worst is CLM/2018-19/MON/009 at 176 days.
7. **"Which policy classes have had the highest rate increase over the last 3 years?"**
   - Tool: `compare_premium_rates(years=3)`.
   - Result: Group Health +9.1%, Cyber +3.7%, EAR/CAR +0.4%. Rates fell in every other class.

## Files

| File | What it is |
| --- | --- |
| `insureguard_mcp/server.py` | Tool registration: schemas with limits, descriptions, read-only annotations, error handling |
| `insureguard_mcp/tools.py` | The seven tools as plain functions over a store |
| `insureguard_mcp/store.py` | Read-only Supabase access (select only, paged), plus an in-memory store for tests |
| `insureguard_mcp/config.py` | Reads `.env` settings and the as-at date |
| `run_server.py` | Launcher for MCP clients |
| `tests/` | 56 tests: every tool on the seed data against independent sums (including the 83.9% FY2021-22 loss ratio from `docs/checks-reconciliation.md`), bad input, not-found cases, and the MCP protocol through the SDK's in-process client |
