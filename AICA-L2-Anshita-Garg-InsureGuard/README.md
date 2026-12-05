# InsureGuard: insurance programme control tower

**AICA Level 2 Capstone Project, Anshita Garg**

InsureGuard is a control tower for a company's **risk cell**. It brings the corporate insurance programme together in one place: policies, renewals, premium, claims and policy wordings. It uses AI to read wordings and incident emails, always showing the clause and page each answer came from.

> **All data is synthetic and fictional.** No real companies, people, policies or claims are used. Amounts are in INR, shown in crore (₹12.50 Cr). Financial years run 1 April to 31 March (FY2024-25).

## What it does

| Page / service | What the risk cell gets |
| --- | --- |
| **Dashboard** | Premium, sum insured, incurred claims and loss ratio for the year; upcoming expiries; open-claim ageing |
| **Policies** | Search and filter every policy; for each one: layers with lead and follower insurers, deductibles and sub-limits, a 5-year premium and rate chart, claims and documents |
| **Premium** | Premium and rate trends by class and financial year, with CSV export |
| **Claims** | Paid and outstanding by FY, causes, largest losses, frequency against severity, ageing, loss ratio, and a register flagging late intimation (more than 7 days). Includes **draft claims** from incident emails, with their notification deadline and a "Mark as intimated" step |
| **Renewals** | 12-month expiry timeline with RAG status (red ≤30 days, amber ≤60, yellow ≤90), a calendar view and a 6-step renewal checklist per policy |
| **AI Analyser** | Upload a policy wording PDF: Claude extracts sum insured, deductibles, sub-limits, exclusions, warranties, conditions and the claim notification period, **each with its verbatim source clause and page**. Upload two years' wordings to get a rated list of changes (High/Medium/Low, broader or narrower for the insured). A reviewer signs off each analysis. |
| **Assistant** | Chat with Claude about the programme. It answers using read-only data tools, and every answer has a **"Data used"** panel showing each lookup, its input and its result. |
| **n8n automations** | (1) Renewal alerts by email at 120/90/60/30 days before expiry. (2) Incident intake: an incident report email is read by AI and matched to its policy, the notification deadline is calculated, a **draft claim** is saved, and the risk cell gets a draft intimation letter **for approval**. Nothing is ever sent to an insurer automatically. |
| **MCP server** | The same read-only tools for Claude Desktop or Claude Code: expiring policies, claim status, premium trend, claims summary, policy gap analysis, claims lists, and rate comparison across classes. |

## Install as an app (PWA)

InsureGuard is a **Progressive Web App**:
- **Computer:** open it in Chrome or Edge and click **Install app** in the top bar (or the install icon in the address bar).
- **Android:** use **Add to Home screen**.
- **iPhone (Safari):** choose **Share → Add to Home Screen**.

It then opens in its own window with the InsureGuard icon, with shortcuts to Renewals, Claims and the Assistant. Figures are always loaded live: the service worker (`apps/web/public/sw.js`) caches only the icons and an offline page, never any data.

## How it is built

```
apps/web               Next.js 14 + TypeScript + Tailwind + shadcn/ui + Recharts   (web app and /api/assistant)
services/ai-api        FastAPI + Claude API + pdfplumber                          (policy analysis, comparison, incident extraction)
services/mcp-server    Official MCP Python SDK                                    (read-only tools for Claude)
db                     Supabase Postgres: schema, RLS, migrations, synthetic seed data, check queries
n8n                    Importable workflows (no credentials) + their tested SQL and code
samples                Synthetic policy wording PDFs for the AI Analyser
docs                   ERD, reconciliation, security review, deployment guide
scripts                Deployment smoke test
```

Principles applied throughout:
- **AI provenance:** every AI-extracted value is stored with its source clause and page. Quotes are checked against the document, and any that can't be found are flagged. AI output carries a "check against the original wording" notice and a reviewer sign-off.
- **Human in the loop:** draft claims and intimation letters are only *drafts* until a person approves and sends them.
- **Security:** keys stay on the server, and the Supabase service-role key is never sent to the browser. Row level security is on. Uploads are checked by type, size and page count, and requests from other sites are refused (details in `docs/security-review.md`).

## Run it locally

### Quick start on Windows: `start-insureguard.bat`
Double-click **`start-insureguard.bat`** in the project folder. It:
1. checks that Node.js (20+) and Python (3.10+) are installed;
2. creates `.env` and `apps/web/.env.local` from the examples if they are missing, and opens `.env` in Notepad if the Supabase or Claude keys are empty;
3. installs every library: the web app's npm packages and a Python environment each for the AI API and the MCP server. It only does this the first time, or when a requirements file changes;
4. starts the web app (port 3000), the AI API (port 8000) and, if installed, n8n (port 5678), each in its own window;
5. waits until the app answers, then opens http://localhost:3000/dashboard.

Options: `start-insureguard.bat setup` (install only), `reinstall` (fresh install of every library), `no-n8n`, `no-browser`.
To stop everything, double-click **`stop-insureguard.bat`**.

### Step by step

Needs Node.js 20+, Python 3.10+ and a Supabase project.

1. Copy `.env.example` to `.env` and fill in `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `ANTHROPIC_API_KEY`. Copy `apps/web/.env.example` to `apps/web/.env.local`.
2. **Database:** in the Supabase SQL Editor, run `db/schema.sql`. Then load the synthetic data with `pip install -r db/requirements.txt` and `python db/seed.py`.
3. **Web app:**
   ```powershell
   cd apps/web; npm install; npm run dev
   ```
   Then open http://localhost:3000.
4. **AI API:**
   ```powershell
   cd services/ai-api; python -m venv .venv; .\.venv\Scripts\pip install -r requirements-dev.txt; .\.venv\Scripts\python -m uvicorn app.main:app --port 8000
   ```
5. **n8n** (optional): see `n8n/README.md`. **MCP server** (optional): see `services/mcp-server/README.md`.

Each folder's README has the details. `docs/deployment.md` covers hosting on Vercel and Render/Railway.

## Tests

| Suite | Command | Tests |
| --- | --- | --- |
| AI API | `cd services/ai-api; .\.venv\Scripts\python -m pytest -q` | 47 |
| MCP server | `cd services/mcp-server; .\.venv\Scripts\python -m pytest -q` | 82 |
| Seed helpers | `python -m pytest db/tests -q` | 17 |
| Web helpers (vitest) | `cd apps/web; npm test` | 36 |

The tests cover the financial year at 31 March / 1 April, the loss ratio, renewal RAG thresholds, the notification deadline, AI provenance checks, input validation and the security guards. Every on-screen total was reconciled with SQL (`docs/checks-reconciliation.md`).

## Course modules used

- **Python:** AI API, MCP server, seed data and sample PDFs.
- **Full-stack web app:** Next.js front end on a Supabase database, deployable to the web.
- **n8n workflow automation:** renewal alerts and incident intake.
- **Agentic AI and MCP:** the InsureGuard MCP server and the tool-using Assistant.
- **Claude API:** throughout, with structured outputs and source-backed answers.
