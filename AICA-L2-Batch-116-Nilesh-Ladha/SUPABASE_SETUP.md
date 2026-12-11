# Optional: save work to Supabase (about 10 minutes)

When Supabase is connected, every Accept / Edit / Reject decision is saved to a database: commentary, audit observations, executive summary and account mapping. A user opens a **workspace** (name + passcode) in the sidebar, and next time, on any device, opening the same workspace restores the work.

Without Supabase the app still works fully, but saving is limited to the browser session plus the CSV download.

## 1. Create the table
1. Sign in at https://supabase.com and open your project, or create a new one (free plan).
2. Click **SQL Editor → New query**, paste the SQL below and click **Run**.

```sql
create table if not exists public.finsight_review_log (
  id           bigint generated always as identity primary key,
  workspace_id text not null,
  created_at   timestamptz not null default now(),
  timestamp text, reviewer text, period text, module text, item text,
  ai_output text, decision text, final_text text, source text, company text
);
create index if not exists finsight_review_log_ws_idx on public.finsight_review_log (workspace_id, created_at);
alter table public.finsight_review_log enable row level security;
-- No policies on purpose: only the server-side secret key can read or write this table.
revoke all on table public.finsight_review_log from anon, authenticated;
grant select, insert on table public.finsight_review_log to service_role;
```

Row Level Security is switched on with **no policies**, and only the server's secret key is granted access. The public (publishable) key cannot read or write this table. This works whether or not *Grant API access to new tables automatically* was ticked when the project was created.

## 2. Copy two values
In **Project Settings**:
- **Project URL:** in **Data API** (or the project's Connect dialog), for example `https://abcdefgh.supabase.co`
- **Secret key:** in **API Keys → Publishable and secret API keys → Secret keys**, starting with `sb_secret_`. If you only see legacy keys, click **Create new API keys** first.

**Never** put the secret key in GitHub, the report or the slides. It has full access to the project.

## 3. Add them to the app
**On Streamlit Cloud:** open **App settings → Secrets** and add these lines under the Gemini key:
```
GEMINI_API_KEY = "your-gemini-key"
SUPABASE_URL = "https://abcdefgh.supabase.co"
SUPABASE_KEY = "sb_secret_..."
```
Save. The app restarts within a minute.

**On your laptop:** add the same three lines to the `.env` file, using the form `NAME=value` without spaces.

## 4. Check it
In the app sidebar, under **💾 Save my work (cloud)**, enter a workspace name and a passcode and click **Open workspace**. Accept any AI draft, and the message should say *saved to your cloud workspace*. In Supabase you can see the row in **Table Editor → finsight_review_log**.

## Good to know
- **Pausing:** Supabase pauses free projects after about a week with little database activity. If that happens, the app keeps working with session saving and shows a message. Open the Supabase dashboard and click **Resume project**, and your data is kept. Use the app, or open a workspace, at least once a week during the evaluation period.
- **Privacy:** workspaces are identified by a one-way hash of the name and passcode, so users can't see each other's work. Use dummy or anonymised data only.
- **For ICAI's own deployment:** point `SUPABASE_URL` and `SUPABASE_KEY` at ICAI's own Supabase project, or replace `engine/storage.py` with any database. The rest of the app does not change.
