# Deploying InsureGuard

| Part | Where | Config in the repo |
| --- | --- | --- |
| Web app (`apps/web`, Next.js 14) | **Vercel** | `apps/web/vercel.json` |
| AI API (`services/ai-api`, FastAPI) | **Render** or **Railway** (Docker) | `services/ai-api/Dockerfile`, `render.yaml` (repo root), `services/ai-api/railway.json` |
| Database | **Supabase** (already hosted) | `db/schema.sql`, `db/migrations/` |
| MCP server, n8n | Stay local (see the end) | — |

All data is synthetic. Keys go only into each platform's environment settings, never into the repo.

**Before you make it public:** a deployed web app can read the database and spend Claude credits (/assistant, /analyser). Set **`SITE_PASSWORD`** on Vercel. Every page and API route will then ask for a user name and password (HTTP Basic auth, `apps/web/middleware.ts`).

---

## 1. Deploy the AI API (Render or Railway)

Deploy this first, because the web app needs its URL.

### Render (Blueprint)
1. Push the repo to GitHub.
2. In Render, choose **New → Blueprint**, pick the repository, and Render reads `render.yaml`. It sets up:
   - service `insureguard-ai-api`, Docker, root `services/ai-api`;
   - health check `/health`;
   - region Singapore.
3. When it asks for the secret values, fill in:
   - `ANTHROPIC_API_KEY`
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `AI_API_CORS_ORIGINS`: for now `https://placeholder.vercel.app`; you set the real URL in step 3.
4. Deploy, then open `https://<service>.onrender.com/health`. It should show `"status":"ok"`, `"anthropic_key_set":true` and `"supabase_configured":true`.

To set it up without the Blueprint: **New → Web Service**, Root Directory `services/ai-api`, Runtime **Docker**, Health Check Path `/health`, then the same environment variables.

The free Render plan sleeps after inactivity: the first request after a pause takes about a minute.

### Railway (alternative)
1. **New Project → Deploy from GitHub repo**, pick the repository.
2. In the service's **Settings → Root Directory**, enter `services/ai-api`. Railway then uses `railway.json`: Dockerfile build, health check `/health`.
3. Under **Variables**, add the same variables as for Render.
4. Under **Settings → Networking**, choose **Generate Domain**.

### Without Docker (start command)
Any Python host works with:
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`

Run both from `services/ai-api`.

## 2. Deploy the web app (Vercel)

1. In Vercel, choose **Add New → Project** and import the GitHub repository.
2. **Root Directory:** `apps/web`. Framework preset **Next.js**, detected automatically. The install, build and region (`bom1`, Mumbai) come from `apps/web/vercel.json`.
3. **Environment Variables** (Production, and Preview if you use previews):

   | Name | Value |
   | --- | --- |
   | `SUPABASE_URL` | your Supabase project URL |
   | `SUPABASE_SERVICE_ROLE_KEY` | service role key (Supabase → Project Settings → API) |
   | `ANTHROPIC_API_KEY` | your Claude API key |
   | `NEXT_PUBLIC_AI_API_URL` | the AI API URL from step 1, e.g. `https://insureguard-ai-api.onrender.com` (no trailing slash) |
   | `INSUREGUARD_AS_OF` | `2026-03-31` while you use the synthetic snapshot; remove it for live dates |
   | `SITE_PASSWORD` | a password for the demo, strongly recommended |
   | `SITE_USERNAME` | optional; default `insureguard` |

4. **Deploy.** Note the production URL, e.g. `https://insureguard.vercel.app`.

`NEXT_PUBLIC_AI_API_URL` is built into the browser code. If you change it, **redeploy** (Deployments → ⋯ → Redeploy).

`/api/assistant` exports `maxDuration = 300` seconds. If long answers are cut off, check the Functions → Max Duration limit for your Vercel plan.

## 3. Restrict CORS to the Vercel domain

1. On Render or Railway, set `AI_API_CORS_ORIGINS` to **exactly** the Vercel production URL: `https://insureguard.vercel.app`. That's the scheme and host, with no path or trailing slash. For a custom domain, list both, separated by commas.
2. Redeploy or restart the AI API.

What the AI API then does:
- Its CORS answers only that origin, with only the `Content-Type` header and no credentials.
- `OriginGuard` refuses any POST from another site with 403, including `localhost` and Vercel **preview** URLs (`insureguard-git-….vercel.app`).
- `*` and malformed values are refused at start-up, so a typo can't open it up.
- Requests with no `Origin` header, such as n8n or curl, are still allowed.

## 4. Smoke test

```powershell
$env:SITE_PASSWORD = "<the password you set>"   # only if you set one; this shell only
python scripts/smoke_test.py --web https://insureguard.vercel.app --api https://insureguard-ai-api.onrender.com
```

It makes no Claude calls and costs nothing. It exits with code 1 if any check fails. The same script works locally:
`python scripts/smoke_test.py --web http://localhost:3000 --api http://127.0.0.1:8000`

### Checklist

Automatic (`scripts/smoke_test.py`):
- [ ] AI API `/health` is 200, with the Claude key and Supabase both configured
- [ ] AI API CORS allows the Vercel URL and no other site
- [ ] AI API refuses a POST from another site (403)
- [ ] AI API lets the web app's POST reach validation (400 for an empty email, no Claude call)
- [ ] AI API refuses a declared 50 MB body (413)
- [ ] Web pages ask for the site password when `SITE_PASSWORD` is set (401)
- [ ] `/dashboard`, `/policies`, `/premium`, `/claims`, `/renewals`, `/analyser` and `/assistant` all answer 200
- [ ] `/assistant` doesn't show "not configured"
- [ ] The claims CSV export downloads
- [ ] `/api/assistant` refuses another site (403) and a non-JSON body (415), and validates a request (400)
- [ ] Security headers are sent (`X-Frame-Options: DENY`)

By hand, in a browser:
- [ ] **Dashboard** shows figures as at 31 Mar 2026 (or today if `INSUREGUARD_AS_OF` is unset).
- [ ] **Policies:** open one policy; layers, premium chart and claims load.
- [ ] **Renewals:** tick a checklist step, reload, and it's still ticked. (This writes one row; untick it afterwards.)
- [ ] **AI Analyser:** the status shows the AI service as connected. Upload `samples/property_policy_2025-26.pdf` with "save" off; terms with clause and page appear. *One Claude call, a few cents.*
- [ ] **Assistant:** ask a starter question; the answer has "Data used". *One Claude call, a few cents.*
- [ ] **Browser console** (F12) shows no errors, in particular no CORS errors on the Analyser.

---

## Environment variables

Every variable the code reads, and where it's set for deployment. **Secret** values go only into the platform's settings (Vercel, Render or Railway) or your local `.env`; never into git.

| Variable | Secret | Set on | Read by | Purpose / notes |
| --- | --- | --- | --- | --- |
| `SUPABASE_URL` | no | Vercel, Render/Railway, local `.env` | web `lib/supabase/server.ts`; AI API `app/config.py`; MCP `insureguard_mcp/config.py`; `db/seed.py` | Supabase project URL. |
| `SUPABASE_SERVICE_ROLE_KEY` | **yes** | Vercel, Render/Railway, local `.env` | the same four | Bypasses RLS; server-side only. The web reads it only in `server-only` code, and it is never in the browser bundle. |
| `ANTHROPIC_API_KEY` | **yes** | Vercel, Render/Railway, local `.env` | web `app/api/assistant/route.ts` (via `lib/server-env.ts`); AI API `app/claude.py` (SDK) | Claude API key. |
| `ANTHROPIC_AUTH_TOKEN` | **yes** | optional | AI API (SDK, `config.py` health check) | Alternative to the API key; leave unset normally. |
| `NEXT_PUBLIC_AI_API_URL` | no | Vercel (build time), `apps/web/.env.local` | web `lib/analyser/client.ts` (browser) | AI API base URL. Default `http://localhost:8000`. Redeploy after changing. |
| `INSUREGUARD_AS_OF` | no | Vercel (optional), `apps/web/.env.local` | web `lib/dashboard/data.ts` (`resolveAsOf`); MCP `config.py` | As-at date for days left and ages. `2026-03-31` matches the seed snapshot; unset means today in India. |
| `SITE_PASSWORD` | **yes** | Vercel (recommended) | web `middleware.ts` | Turns on HTTP Basic auth for every page and API route. Unset (local) means off. |
| `SITE_USERNAME` | no | Vercel (optional) | web `middleware.ts` | Basic-auth user name; default `insureguard`. |
| `AI_API_CORS_ORIGINS` | no | Render/Railway | AI API `app/config.py` → `app/security.py` | Comma-separated allowed origins, exactly `https://<app>.vercel.app` in production. Default (local) `http://localhost:3000,http://127.0.0.1:3000`. `*` is refused. |
| `AI_API_MODEL` | no | Render/Railway (optional) | AI API `config.py` | Default `claude-opus-5-5`. |
| `AI_API_EFFORT` | no | Render/Railway (optional) | AI API `config.py` | Default `high`. |
| `AI_API_MAX_UPLOAD_MB` | no | Render/Railway (optional) | AI API `config.py` | Per-file limit, default `10`. The request limit is twice this plus 1 MB. |
| `AI_API_MAX_PAGES` | no | optional | AI API `config.py` | Default `300`. |
| `AI_API_MAX_OUTPUT_TOKENS` | no | optional | AI API `config.py` | Default `32000`. |
| `PORT` | no | set by Render/Railway | AI API `Dockerfile` start command | Listening port; default `8000`. |
| `NODE_ENV` | no | set by Next.js/Vercel | web | Not set by hand. |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_ANON_KEY` | no | **leave unset** | `lib/supabase/client.ts` only, which no page imports | Reserved for a future browser login. Not needed to deploy, and the anon key has no data access under RLS anyway. |

Not environment variables, but they need the deployed URLs:
- **n8n workflows** (*Config* node):
  - `appUrl` → the Vercel URL, for links in emails.
  - `aiApiUrl` → the Render/Railway URL. If n8n stays on your laptop, it can still call the deployed AI API: n8n sends no `Origin` header, so the origin guard lets it through.
- **MCP server:** runs locally from Claude Desktop with the repo-root `.env`; it isn't deployed.

## Local development is unchanged

- The web app still reads the repo-root `.env` (via `lib/server-env.ts`) and `apps/web/.env.local`.
- The AI API still reads the repo-root `.env`. In a container there is no repo root, and it reads only the environment.
- With `SITE_PASSWORD` unset, nothing asks for a password.
