# CA Compliance Desk

Compliance due dates and client reminders for Vijay Choudhary & Associates.
Replaces the "clinte master" Google Sheet.

**Status:** all 5 phases built. Not yet run on a real Supabase project or deployed: follow [docs/GO-LIVE.md](docs/GO-LIVE.md).

## First use (owner)

1. **More > Rules and client types:** check each due-date rule, then add your client
   types and tick what applies to each.
2. **Clients > Add client.** Due dates for the next 12 months are generated at once.
3. For ROC and Law check, open the client and use **Change or set own dates**.
4. **More > Deadline extensions** moves one compliance and period for all clients.

## How due dates behave

- Due month = last month of the period + "months after". A day beyond the month's
  end becomes the last day. Weekends and holidays are shown, never shifted.
- "Track due dates from" on a client (default: 1st of this month) stops older items
  appearing as overdue.
- Filed and "not applicable" items are never changed by regeneration. Items already
  due stay visible even if the rule or type changes.
- The daily job moves the 12-month window forward. **Refresh due dates** does it on demand.

## Set up

You need Node 22 or newer.

### 1. Create the Supabase project

1. At supabase.com, create a project in the **Mumbai (ap-south-1)** region.
2. **SQL Editor:** run the files in `supabase/migrations/` one at a time, in name order. Run each once.
   If you ran earlier files already, run only the ones you have not run.
3. **Authentication > Sign In / Providers:** turn **off** "Allow new users to sign up".
4. **Authentication > URL Configuration:** set the Site URL to the app's address
   (`http://localhost:3100` while testing; the real address after deployment).
5. **Authentication > Emails > SMTP:** add your own SMTP sender. Supabase's built-in
   sender is heavily limited and not meant for real use.
6. **Authentication > Emails > Templates:** change the link in two templates.

   Invite user:

   ```html
   <a href="{{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&type=invite">Accept invitation</a>
   ```

   Reset password:

   ```html
   <a href="{{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&type=recovery">Reset password</a>
   ```

### 2. Configure and run

Copy `.env.example` to `.env.local` and fill it in from **Project Settings > API**.

```powershell
npm install
```

```powershell
npm run create-owner -- you@example.com "Your Name"
```

```powershell
npm run dev
```

Open the invitation email, choose a password, and sign in at http://localhost:3100.
Add staff from **More > Manage staff**.

## Environment variables

| Name | Used for | Secret? |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Project address | No |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Signed-in access, limited by row-level security | No |
| `SUPABASE_SECRET_KEY` | Invites and server-only work. Bypasses all security rules | **Yes** |
| `CRON_SECRET` | Protects the daily job | **Yes** |
| `VAULT_KEY` | Encrypts portal logins | **Yes, and keep a backup** |
| `APP_URL` | Where `npm run daily` sends its call (optional) | No |
| `RESEND_API_KEY`, `SUMMARY_EMAIL_TO`, `SUMMARY_EMAIL_FROM` | Optional summary email | Key: **Yes** |

## Tests

```powershell
npm test
```

```powershell
npm run typecheck
```

Permission tests run the real migrations in PGlite (Postgres inside Node), so no
Docker or Supabase account is needed. They stand in for Supabase's `auth` schema,
so also check staff access once on your real project.

Browser tests use the Edge already on Windows and a local stand-in with invented data
(`$env:E2E_BROWSER = "chrome"` to use Chrome):

```powershell
npm run test:e2e
```

They leave a test build behind, so run `npm run build` again before `npm run start`.

## Roles

| Data | Owner | Staff |
|---|---|---|
| Clients, notes, filings | full | read and edit, no delete, cannot move due dates |
| Compliance reminders | full | queue and send |
| Rules, types, templates | edit | read (no payment templates) |
| Fees, bills, receipts, payment reminders | full | none |
| Credential vault | owner-only database functions | none |
| Users, audit log | manage / read | none |

Staff are removed by taking away access, not by deleting the account, so the
history of who filed and sent what stays intact.

## Reminders

- **Remind** on any filing opens its message; **Send on WhatsApp** opens WhatsApp,
  where you press Send. The app records it as sent at that tap. It cannot know
  whether you pressed Send in WhatsApp; if you did not, queue it again.
- The message is written when shown, so template edits and extensions are picked up.
- Marking a filing filed removes its queued reminder.
- Edit wording in **More > Message templates**.
- To add the WhatsApp Business Cloud API later, implement `send` in
  `src/lib/messaging/channel.ts`. The screens stay the same. Meta also requires
  pre-approved message templates for messages you start.

## Daily job (9:00 AM India time)

It generates due dates, and queues reminders for overdue items and items due within
2 days (at most once in 3 days per filing; clients are never messaged automatically).
Turn a compliance off with **Remind clients automatically** in Rules.

Run it locally: set `CRON_SECRET` (32+ random characters) in `.env.local`, start the
app, then in a second terminal:

```powershell
npm run daily
```

After deployment, schedule it with `supabase/schedule-daily-job.sql`. If it stops or
fails, the owner sees a warning on Today.

A summary email (counts only) is optional: set `RESEND_API_KEY`,
`SUMMARY_EMAIL_TO` and `SUMMARY_EMAIL_FROM`.

## Payments (owner)

- Each client has a ledger: opening balance, bills and receipts. Net due is always
  calculated from it.
- Set a client's monthly fee on their **Payments** tab. Then **Payments > Raise bills**
  bills everyone for the month in one step. Bills are never raised automatically.
- From each client's reminder day (default the 2nd), the daily job queues one payment
  reminder a month for anyone who owes. Paying in full removes a waiting one.
- Deleting a ledger entry is recorded in the audit log.

## Credential vault (owner)

Create the key once and put it in `.env.local` (and in the host's settings):

```powershell
node -e "console.log(require('crypto').randomBytes(32).toString('base64'))"
```

- **If this key is lost or changed, saved logins cannot be read again.** Keep a copy
  offline, away from database backups.
- Logins are encrypted (AES-256-GCM) before they reach the database.
- Viewing one needs your app password again, hides after 60 seconds and is logged.
  Five wrong passwords in 15 minutes block viewing for a while.

## Audit log

**More > Audit log** shows who filed, sent reminders, changed money and viewed logins.

## Import, backups, deployment

See [docs/GO-LIVE.md](docs/GO-LIVE.md).

| Command | What it does |
|---|---|
| `npm run import` | Checks the CSVs in `import/` and writes a report. Add `-- --apply` to create records |
| `npm run import:vault` | Separate step for portal logins. Add `-- --apply` to encrypt and store them |
| `npm run backup` | Saves all data to `backups/` |

If the `clintes` tab is out of date, create `import/mapping.json` with
`{ "ignoreTabs": ["clintes"] }`. Clients then come from every other tab that has a firm-name
column such as `NAME OF FIRM`; a tab that only has a person's `NAME` adds none.

Add `"monthNameMeans": "filed"` when a status cell such as `November` means "filed up to
November". On the GST tab, a `SCHEME` starting `QRMP` gets the quarterly returns and
`CLOSED` gets none.
