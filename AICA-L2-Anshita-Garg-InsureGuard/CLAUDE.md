# InsureGuard

An insurance programme control tower for a corporate risk cell.

## Stack

- **Web:** Next.js 14 + TypeScript + Tailwind CSS + shadcn/ui + Recharts (`apps/web`)
- **Database:** Supabase Postgres (`db`)
- **AI API:** FastAPI (`services/ai-api`) calling the Claude API
- **MCP:** MCP server exposing InsureGuard data and tools (`services/mcp-server`)
- **Automation:** n8n workflows (`n8n`)

## Repository layout

| Path | Purpose |
| --- | --- |
| `apps/web` | Next.js front end |
| `services/ai-api` | FastAPI service for AI extraction and analysis |
| `services/mcp-server` | MCP server |
| `db` | Supabase schema, migrations, seed data |
| `n8n` | Exported n8n workflows |
| `docs` | Project documentation |
| `samples` | Synthetic sample documents (policies, schedules, etc.) |

## Rules

- **All data is synthetic and fictional.** Never use real companies, people, policies or claims.
- **Never commit secrets.** Keep keys in `.env` (git-ignored); list variable names only in `.env.example`.
- **Money:** store amounts in INR rupees (whole rupees, numeric type); display them in crore (1 crore = 1,00,00,000 rupees), e.g. `₹12.50 Cr`.
- **Financial year:** runs 1 April to 31 March, labelled like `FY2024-25` (1 Apr 2024 – 31 Mar 2025).
- **AI provenance:** every AI-extracted value must store its source clause and page number alongside the value.
- **Commits:** commit after each task with a clear, descriptive message.
