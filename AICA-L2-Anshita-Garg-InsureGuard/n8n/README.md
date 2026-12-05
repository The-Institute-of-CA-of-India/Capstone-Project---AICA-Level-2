# n8n workflows

## Renewal alerts (`renewal-alerts.workflow.json`)

Every day at 08:00 IST, the workflow emails one alert for each active policy whose `period_end` is exactly 120, 90, 60 or 30 days away. It skips any policy that has already had an alert sent for that threshold. Each sent alert is recorded in `public.alerts`.

```
Daily 08:00 IST → Config → Find due renewals → Build email → Send renewal email → Record alert
 (Schedule)       (Set)     (Postgres)          (Code)        (Send Email/SMTP)    (Postgres)
```

The import file has **no credentials**. After importing you attach your own credentials to three nodes.

### Nodes and settings

**1. Daily 08:00 IST** (Schedule Trigger, v1.2)
- Trigger interval: Days, every 1 day, hour 8, minute 0.
- The time is read in the workflow's time zone. The workflow settings set **Timezone = Asia/Kolkata**, so it fires at 08:00 IST (02:30 UTC) whatever the n8n server's own zone is.

**2. Config** (Edit Fields / Set, v3.4). Edit these values; they are the only things to change:

| Field | Example | Meaning |
| --- | --- | --- |
| `alertTo` | `risk-cell@example.com` | Address that receives the alerts. The run stops with a clear error if it is blank. |
| `alertFrom` | `insureguard-alerts@example.com` | Sender. Your SMTP account must be allowed to send as this address. |
| `appUrl` | `http://localhost:3000` | InsureGuard web app, used for links in the email. Blank leaves the links out. |
| `thresholds` | `120,90,60,30` | Days before expiry that trigger an alert. |
| `asOf` | *(blank)* | Blank = today in India. Set a `YYYY-MM-DD` date to test with the synthetic data. |

**3. Find due renewals** (Postgres, v2.5, *Execute Query*)
- Query: [`sql/find_due_renewals.sql`](sql/find_due_renewals.sql).
- Query Parameters (Options): `{{ [ $json.asOf, $json.thresholds ] }}`. This is an array, so the commas inside `thresholds` aren't split.
- What it returns: active policies where `period_end − today` equals one of the thresholds. "Today" is computed in the Asia/Kolkata time zone, not the database's UTC.
- Each row has: policy number, class, insured, expiry, days left, lead insurer, broker, latest premium and FY, and the renewal checklist steps already done (from `renewal_tasks`).
- Skipped: a policy is left out when `alerts` already has a row for the same policy, the same `alert_type` (`renewal_90d` and so on) and the same `due_date` (today), with `sent_at` filled in. A pending row with `sent_at` empty does not block sending.
- Dates come back as text (`'2026-03-31'`), so n8n cannot shift them by a time zone.
- If nothing is due, the node returns no rows and the run ends here.

**4. Build email** (Code, v2, *Run Once for All Items*, JavaScript)
- Code: [`code/build_email.js`](code/build_email.js). It builds one email per row, as plain text and HTML.
- Subject format: `[InsureGuard] Renewal in 30 days: IG/OFF/2025-26/0001 (Offshore Property/OEE), expires 31 Mar 2026`
- Facts listed: policy, class, insured, lead insurer, broker, expiry date, days left, current premium in crore, and checklist progress with the next step.
- **What to do next**, by threshold:
  - **120 days:** start the renewal and prepare the information pack (due at 90 days).
  - **90 days:** send the pack to the broker and get a quote timetable.
  - **60 days:** chase quotes (due at 45 days) and compare wordings in the AI Analyser.
  - **30 days:** finalise terms, get approval by day 21 and the cover note by day 7, and pay the premium before cover starts (Insurance Act s. 64VB).
  - If the checklist is already complete, it says to confirm the renewed policy documents instead.
- Any overdue checklist steps are listed with their target dates. Links point to the renewal checklist and the policy page.
- All text from the database is HTML-escaped. Rows without a policy are skipped.
- Output fields: `to`, `from`, `subject`, `text`, `html`, `policyId`, `alertType`, `dueDate`.

**5. Send renewal email** (Send Email, v2.1)
- Settings: From `{{ $json.from }}`, To `{{ $json.to }}`, Subject `{{ $json.subject }}`, Email Format *Both*, Text `{{ $json.text }}`, HTML `{{ $json.html }}`, Append n8n Attribution off.
- Settings tab: **Retry On Fail** on, 3 tries, 5 s apart.
- Credential: **SMTP**. For Gmail, use App-password SMTP (`smtp.gmail.com`, port 465, SSL), or replace this node with the **Gmail** node: Resource *Message*, Operation *Send*, To `{{ $json.to }}`, Subject `{{ $json.subject }}`, Email Type *HTML*, Message `{{ $json.html }}`. Keep the same connection to *Record alert*.

**6. Record alert** (Postgres, v2.5, *Execute Query*)
- Query: [`sql/record_alert.sql`](sql/record_alert.sql). It inserts `policy_id`, `alert_type`, `due_date`, `sent_at = now()` and `channel = 'email'`.
- Query Parameters: `{{ [ $('Build email').item.json.policyId, $('Build email').item.json.alertType, $('Build email').item.json.dueDate ] }}`
- It runs only for emails that sent successfully, so a failed send is never recorded as sent.

### Credentials to add after import

1. **Postgres**, on *Find due renewals* and *Record alert*.
   - Where to find it: Supabase → Project Settings → Database → Connection string.
   - Host: `db.<project-ref>.supabase.co`, or the pooler host if your n8n can't use IPv6.
   - Settings: database `postgres`, port `5432` (session pooler `5432`, transaction pooler `6543`), SSL *require*.
   - For least privilege, use a dedicated role rather than `postgres`:
     ```sql
     create role n8n_alerts login password '<choose one>';
     grant usage on schema public to n8n_alerts;
     grant select on public.policies, public.policy_classes, public.policy_layers, public.insurers,
                      public.brokers, public.premium_history, public.renewal_tasks, public.alerts to n8n_alerts;
     grant insert on public.alerts to n8n_alerts;
     alter role n8n_alerts bypassrls;  -- these tables use RLS; alternatively add policies for this role
     ```
2. **SMTP** (or Gmail OAuth2), on *Send renewal email*.

Credentials stay in n8n's encrypted credential store. They are never in this file or in git.

### Import and test

1. In n8n: **Workflows → Import from file** → `n8n/renewal-alerts.workflow.json`.
2. Add the credentials above and edit **Config** (set `alertTo` to an inbox you can read).
3. **Test with the synthetic data** (it is a snapshot whose policies end in 2026): set Config `asOf` to one of these dates, then click **Execute workflow**:

   | `asOf` | Alerts |
   | --- | --- |
   | `2026-03-01` | 8 × 30-day (all policies ending 31 Mar 2026) |
   | `2026-03-02` | 1 × 120-day (Marine Hull, ending 30 Jun 2026) |
   | `2026-04-01` | 1 × 90-day (Marine Hull) |
   | `2026-12-01` | 1 × 30-day (Group Health, ending 31 Dec 2026) |
   | `2026-03-03` | none |

   Run it a second time with the same `asOf`: nothing is sent, because the alerts are now recorded.
4. Clear `asOf`, then switch the workflow **Active**.

To remove test rows afterwards, delete `alerts` rows with your test `due_date`.

### Behaviour to know

- **"Exactly" means exactly.** If n8n is down on the day a policy is 90 days out, that 90-day alert is not sent later. For catch-up, change the join in `find_due_renewals.sql` from `p.period_end - pr.today = t.days` to `p.period_end - pr.today between 0 and t.days`. With that change, the not-yet-sent check also needs to match on the threshold for this term rather than on today's date.
- **One email per policy and threshold.** Each alert is acted on and recorded on its own. Eight policies expiring on the same day give eight emails.
- **Cancelled or renewed policies** (`status` not `active`) are skipped.

### Rebuilding the JSON

The workflow file is generated from the SQL and JS files, which are tested:

```powershell
python n8n/build_workflow.py
```

**What was checked:**
- **The SQL**, against `db/schema.sql` and the seed data in PGlite (24 checks):
  - every threshold date in the table above;
  - agreement with independent day arithmetic on 8 dates;
  - an alert is not sent twice, and a pending one doesn't block sending;
  - cancelled policies are skipped;
  - dates come back as text.
- **The Code node**, on those rows (23 checks): the content for each threshold, overdue steps, a completed checklist, HTML escaping, a missing `alertTo`, and empty input.
- **The JSON:** it parses, its connections match its nodes, and it contains no credentials.
- **Not yet checked:** the import into a running n8n instance.

---

## Incident intake (`incident-intake.workflow.json`)

When an incident report email arrives, the workflow:
1. Reads the facts with the AI API.
2. Matches the policy and works out the notification deadline.
3. Saves a claim with status **draft**.
4. Emails **you** a draft intimation to approve.

**It never emails an insurer or a broker.** Every email it sends goes to Config `reviewTo`. The intimation is a draft inside that email, and you send it yourself after checking it.

```
Incident email received ─┐
 (Email Trigger, IMAP)   ├→ Config → Prepare email → Extract incident (AI API) → Match policy → Build draft claim → Ready to save?
Test: run with sample ───┘   (Set)     (Code)          (HTTP Request)             (Postgres)     (Code)              (If)
 → Sample incident email                                                                              true  → Save draft claim → Email draft for approval
   (Manual + Code)                                                                                             (Postgres)          (Send Email)
                                                                                                      false → Email: needs manual review (Send Email)
```

### Before you start

1. **Run the migration.** Run [`db/migrations/003_draft_claims.sql`](../db/migrations/003_draft_claims.sql) in the Supabase SQL Editor. It adds:
   - the `draft` status;
   - the deadline and AI-source columns on `claims`;
   - `policies.claim_notification_days`, filled in for the seeded policies.
2. **Start the AI API.** See [services/ai-api/README.md](../services/ai-api/README.md). It must be reachable from n8n at Config `aiApiUrl`, default `http://127.0.0.1:8000`.
3. **Run n8n on this computer**, not n8n Cloud. A hosted n8n can't reach the AI API on your laptop: to it, `127.0.0.1` is its own server. **Start it with localhost allowed:** `powershell -ExecutionPolicy Bypass -File n8n\start_n8n.ps1`. Recent n8n versions have SSRF protection, which blocks HTTP Request nodes from calling `127.0.0.1`. Without this step, *Extract incident* fails with "The request was blocked because it resolves to a restricted IP address". The script sets `N8N_SSRF_ALLOWED_IP_RANGES=127.0.0.1/32,::1/128` for that n8n only. The protection stays on and all other private ranges stay blocked.

### Nodes and settings

**1a. Incident email received** (Email Trigger (IMAP), v2)
- Settings: Mailbox `INBOX`, Action *Mark as Read*, Format *Simple*, Download Attachments off, Custom Email Rules `["UNSEEN"]`.
- It checks the mailbox for unread mail and emits one item per email.
- Credential: **IMAP**.

**1b. Test: run with sample** (Manual Trigger) → **Sample incident email** (Code)
- Gives one synthetic email in the same shape as the trigger: a fire at the Suvarnarekha terminal on 10 Mar 2026, policy `IG/OFF/2025-26/0001`, estimated at INR 6.5 crore.
- Code: [`code/sample_incident_email.js`](code/sample_incident_email.js).

**2. Config** (Edit Fields / Set, v3.4, *Include Other Input Fields* on, so the email passes through)

| Field | Default | Meaning |
| --- | --- | --- |
| `reviewTo` | `risk-cell@example.com` | **Your** address. Every email goes here. The run stops if it is blank. |
| `reviewFrom` | `insureguard-alerts@example.com` | Sender. Your SMTP account must allow it. |
| `aiApiUrl` | `http://127.0.0.1:8000` | The InsureGuard AI API. Use `127.0.0.1`, not `localhost`: n8n may look up `localhost` as IPv6 `::1`, where the API doesn't listen, and fail with "The service refused the connection". |
| `appUrl` | `http://localhost:3000` | Web app, for the policy link. Blank leaves the link out. |
| `subjectFilter` | `incident` | Only emails whose subject contains one of these words are read (comma-separated, any case). Blank reads every email. This keeps ordinary mail away from the AI API. |
| `defaultNotificationDays` | *(blank)* | Used only for a policy with no notification period recorded. The email labels it DEFAULT. Blank sends the email to manual review instead. |
| `asOf` | *(blank)* | Blank = today in India. Set a `YYYY-MM-DD` date to test the days-left wording. |

**3. Prepare email** (Code, *Run Once for All Items*)
- Code: [`code/normalise_email.js`](code/normalise_email.js).
- It applies `subjectFilter`, then maps each email to `{subject, body, body_html, sender, sent_at, message_id}`.
- `message_id` is the `Message-ID` header, or a hash of the email if the header is missing.

**4. Extract incident (AI API)** (HTTP Request, v4.2)
- Request: POST `{{ aiApiUrl }}/extract-incident`, Body Content Type *JSON*, Specify Body *Using JSON*, JSON `{{ JSON.stringify($json) }}`.
- Settings: Timeout 180 s, Retry On Fail 2 tries.
- The response has `date_of_loss`, `location`, `cause`, `description`, `estimated_loss` and `policy_reference`. Each comes with its verbatim `source_text`, or is null when the email doesn't say.

**5. Match policy** (Postgres, v2.5, *Execute Query*)
- Query: [`sql/match_incident_policy.sql`](sql/match_incident_policy.sql).
- Parameters: `{{ [ ($json.policy_reference || {}).value || '', ($json.date_of_loss || {}).value || '', $('Prepare email').item.json.message_id ] }}`
- The policy number from the email must equal `policies.policy_no`, ignoring case and spaces. The query also checks that the date of loss is inside the policy period.
- **Notification days**, taking the first one found:
  1. `policies.claim_notification_days` (the policy register);
  2. the latest **verified** AI analysis of the wording (`claim_notification_period`);
  3. the latest unverified one, labelled NOT verified in the email.
- It always returns one row, so "no match" is reported rather than ending the run. It also returns `existing_claim_no` when this email has already been drafted.

**6. Build draft claim** (Code, *Run Once for All Items*)
- Code: [`code/build_draft_claim.js`](code/build_draft_claim.js).
- **Notification deadline = date of loss + notification days.** For example, 10 Mar 2026 + 30 days = 9 Apr 2026.
- Days left are counted to the deadline: *OVERDUE by n days*, *URGENT: n days left* (3 or fewer), or *n days left*.
- **Ready** means a policy matched, the date of loss is known and inside the period, and there are notification days. A ready item gets:
  - a draft claim number `DRAFT/<class>/<yyyymmdd>/<hash of the email>`;
  - the insert fields;
  - the approval email, containing the facts with their source quotes, the deadline and its basis, and the draft intimation letter.
- **Not ready:** an email to you listing what is missing. Nothing is saved.
- An email already drafted (`existing_claim_no`) is dropped, so it gets no second email.
- A quote the AI API could not find in the email is flagged as a warning, but the draft is still made.
- All text from the email and the database is HTML-escaped.

**7. Ready to save?** (If, v2.2): `{{ $json.ready }}` is true.

**8. Save draft claim** (Postgres, *Execute Query*)
- Query: [`sql/insert_draft_claim.sql`](sql/insert_draft_claim.sql). The query parameters are listed at the top of the file.
- What it saves:
  - status `draft`, `intimation_date` empty, `reserve` and `paid` 0;
  - `estimated_loss`, `notification_days`, `notification_basis` and `notification_deadline`;
  - `source_ref` (the Message-ID);
  - `ai_extraction`: every AI value with its `source_clause` (the email text) and `page` 1.
- `on conflict (source_ref) do nothing`: an email saved before returns no row, so no second approval email is sent.

**9. Email draft for approval** and **Email: needs manual review** (Send Email, v2.1)
- To `{{ … .to }}` (always `reviewTo`), Email Format *Both*, Retry On Fail 3 tries.
- Credential: **SMTP**.

### Credentials to add after import

| Node | Credential | Test setup with Ethereal (no Gmail needed) |
| --- | --- | --- |
| Incident email received | **IMAP** | Host `imap.ethereal.email`, port `993`, SSL on, your Ethereal user and password |
| Match policy, Save draft claim | **Postgres** | Same Supabase credential as the renewal workflow |
| Both email nodes | **SMTP** | Host `smtp.ethereal.email`, port `587`, SSL off, same Ethereal user and password |

Gmail works for IMAP and SMTP only with an app password (2-Step Verification on). Otherwise use the Gmail Trigger and Gmail nodes with Sign in with Google.

### Test

1. Import `n8n/incident-intake.workflow.json`, add the credentials and set Config `reviewTo` (and `reviewFrom`) to your test inbox.
2. On **Test: run with sample**, click **Execute workflow**. You should see:
   - **Extract incident** returns date of loss 2026-03-10, estimated loss 65,000,000, policy `IG/OFF/2025-26/0001`, and every item `verified`;
   - **Match policy** returns 30 notification days from the policy register;
   - **Build draft claim** gives deadline 2026-04-09, *OVERDUE* (the sample loss is in March 2026);
   - one claim with status `draft` in Supabase;
   - one "APPROVAL NEEDED" email in your test inbox.
3. Run it again. Nothing new is saved or sent, because that email was already drafted.
4. To try the real trigger, the mailbox needs an unread email with "incident" in the subject. Otherwise the trigger just waits.
   1. Click **Execute workflow** on **Incident email received**. It shows "Waiting for trigger event".
   2. In PowerShell, from the repo root, run `powershell -ExecutionPolicy Bypass -File n8n\send_test_incident_email.ps1`. It asks for your Ethereal username and password and sends a synthetic incident email to that mailbox.
   3. Within about a minute the trigger picks the email up and the run continues. Each email has a new Message-ID, so each one makes a new draft.

   To run it on a schedule instead, switch the workflow **Active**.

To remove the test draft, run this in the Supabase SQL Editor (it can't be undone):

```sql
delete from public.claims where status = 'draft' and source_ref = '<sample-incident-0001@insureguard.example>';
```

### Behaviour to know

- **Drafts are not claims yet.** /dashboard, /claims, the policy pages, `v_loss_ratio_by_year` and `db/checks.sql` leave out `status = 'draft'`. After you send the intimation:
  - set `status` to `intimated`;
  - set `intimation_date`;
  - give the claim its real number.
- **Nothing goes to insurers.** No node sends to an insurer or broker address. The intimation letter is text inside the email to `reviewTo`.
- **AI output must be checked.** Every value in the approval email shows the email text it came from. A quote not found in the email is marked.
- **Matching needs the policy number in the email.** If the email doesn't quote one, it goes to manual review.
- **Cost:** one Claude call per email that passes `subjectFilter`.

### Rebuilding the JSON

```powershell
python n8n/build_incident_workflow.py
```

**What was checked** (PGlite, against `db/schema.sql`, the seed data, and the old schema plus migration 003 run twice; 73 checks):
- the policy match (case and spaces, unknown or missing numbers, loss date outside the period);
- each source of notification days, and the default;
- the insert, the duplicate guard, and the provenance check on `ai_extraction`;
- drafts left out of the loss ratio and checks (2);
- the email wording, the deadline and days left, HTML escaping, and that every email goes to `reviewTo` only.

`POST /extract-incident` has 8 tests in `services/ai-api/tests/test_incident.py`, with Claude faked.

**Live run (5 Dec 2026)** in a local n8n (Node 24, started with `start_n8n.ps1`), using *Test: run with sample*, Gmail IMAP/SMTP and Supabase via the Session pooler:
- Claude extracted all six items, and every source quote was verified in the email.
- One draft was saved: `DRAFT/OFF/20260310/…`, deadline 2026-04-09 (10 Mar + 30 days from the policy register), estimate 65,000,000, no intimation date, reserve 0.
- The approval email arrived in the reviewer's inbox.

**Setup pitfalls we hit:**
- n8n Cloud cannot reach the local AI API, so run n8n locally.
- Use `127.0.0.1`, not `localhost`.
- Supabase's direct `db.<ref>` host is IPv6-only. Use the Session pooler, with user `postgres.<ref>`.
- In *Config*, type values in the **Value** boxes, not the **Name** boxes.
