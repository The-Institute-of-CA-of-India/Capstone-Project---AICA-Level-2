# Prompt 1: the project specification

Given to Claude Code at the start of the project, as typed.

---

---

## Role and goal

You are a senior full-stack engineer. Build **CA Compliance Desk**: a mobile-first web app, installable on a phone like an app (PWA), for a small chartered accountant practice in Jaipur, India (firm: Vijay Choudhary & Associates). It replaces a Google Sheet called "clinte master" and its Google Apps Script automations. Staff will use it as well as the owner, so it needs logins and roles.

Work in phases. After each phase, run the tests, tell me what works and what doesn't, and wait for my "go" before starting the next phase. Before writing code, show me a short plan (stack, folder layout, database schema) and wait for my approval.

## What the current system does (so you can replace it)

**Google Sheet "clinte master" has these tabs:** clintes, GST, PF, ESI, TDS, ROC, Accounting, Payment Reminder, MOP, MOF, other task, OS, Calendar.

- **clintes**: one row per client firm. Columns: firm name, proprietor name, then one status column each for GSTR-1, GSTR-3B, PF Return, ESI Return, TDS Payment, TDS Return, ROC, Law check, Fees, Accounting, plus a summary column. A daily script writes "Due today", "Due tomorrow" or "Due in 2 days" into these cells and colours them red, orange or yellow.
- **Calendar**: one row per client with a **Type** (for example LTD, PF) and, for each compliance, a "day of month" and a full due date typed in by hand each month.
- **GST / TDS / PF / ESI / ROC tabs**: per-client monthly status (DONE or Pending, or the month name), the client's mobile number, a pre-written WhatsApp message with a "Click to send" link, and portal usernames and passwords stored in plain text.
- **Payment Reminder**: per client bill date, current bill amount, receipt amount, opening balance, net due, enrol month, last bill paid, plus a payment reminder message.

**Due-day rules found in the sheet** (day of the month; make these editable data, not hard-coded):

| Compliance | Due day |
|---|---|
| GSTR-1 | 11 |
| GSTR-3B | 20 |
| PF Return | 15 |
| ESI Return | 15 |
| TDS Payment | 7 |
| TDS Return | 30 |
| Fees reminder | 2 |
| Accounting / bank statement | 1 |
| ROC | per client (no fixed day) |

Which compliances apply depends on the client's **Type**. Make the type-to-compliance mapping editable too.

**Known problems in the old script (do not repeat them):**
1. It wiped any cell containing words like "due", "pf", "tds", "fees", which can delete real data.
2. It overwrote the cell that held the filing status.
3. It had no "filed" state, so it kept alerting after filing.
4. It ignored overdue items (only 0 to 2 days ahead).
5. It matched clients by firm name text, so spelling differences broke the link.
6. Messages were typed by hand per tab and went stale (for example a TDS message still said "September 2025").
7. Portal passwords were in plain text in a shared Sheet.

## Users and roles

- **Owner**: everything, including payments, billing, the credential vault, staff management and templates.
- **Staff**: see clients and compliances, mark filings done, queue and send reminders. They must **not** see payments, billing or the credential vault, and must not manage users.
- Email + password login with a password reset flow; owner invites staff. Enforce roles on the **server / database level** (row-level security or equivalent), not only by hiding buttons in the UI.
- Keep an **audit log** (who marked what filed, who sent which reminder, who viewed a vault entry).

## Core features

1. **Today screen** (the home screen): filings that are overdue, due today, due tomorrow, due in 2 days, with filters "Needs attention", "This week", "All pending". Each row has **Mark filed** (with an optional filed date and acknowledgment/ARN number) and **Remind**. Marking filed stops all reminders for that item. Show overdue items clearly.
2. **Clients**: searchable list; client detail with tabs Compliances, Payments (owner only), Logins (owner only), Documents/notes. Client fields: firm name, proprietor, type, mobile (WhatsApp) number, email, GSTIN, PAN, scheme, active/inactive, enrol month.
3. **Automatic due-date generation**: from the rules above, generate each client's filings for every month (rolling 12 months ahead). Do not require typing dates. Allow a one-off date override (for example when the government extends a deadline) that can be applied to all clients for a compliance and month.
4. **Reminder queue**: pick filings (or "add everything due in 2 days"), preview the message, and send. **Version 1 uses click-to-send WhatsApp links** (`https://wa.me/<91number>?text=<encoded message>`) so there is no API cost; the user taps Send in WhatsApp. Normalise phone numbers (strip non-digits, add 91 if missing). Record each reminder as "sent" with time and user. Design the sending code behind an interface so the official WhatsApp Business Cloud API can be added later without UI changes.
5. **Message templates**: editable templates with placeholders such as `{name}`, `{compliance}`, `{period}`, `{due_date}`, `{amount}`, supporting Hindi and English text and emoji. Keep one template per reminder type; seed them from the messages in the sheet, but replace hand-typed dates with placeholders.
6. **Payments** (owner only): bills, receipts, opening balance, net due per client, "send payment reminder", total outstanding. Keep a ledger of bill and receipt entries rather than a single running number.
7. **Credential vault** (owner only): portal logins (GST portal, TRACES, income tax e-filing, API users) stored **encrypted at rest** (for example AES-256-GCM with a key from an environment variable or the platform's secret manager). Show masked by default, require re-entering the owner's password (or a PIN) to reveal, and log every reveal. Never write credentials to logs or send them to the client unless the owner reveals them.
8. **Daily job at 9:00 AM India time (Asia/Kolkata)**: no UI popups. It generates the next due dates and prepares the day's reminder queue; optionally sends the owner a push or email summary of what needs attention.
9. **Dashboard numbers** on the Today screen: overdue count, due this week, outstanding payments (owner only).

## Suggested stack (propose changes if you have a better fit and say why)

- Next.js (App Router) with TypeScript and Tailwind, as an installable PWA (manifest + service worker), mobile-first, works well on a low-end Android phone.
- Supabase (Postgres + Auth + row-level security), or an equivalent if you recommend it. Scheduled job via the platform's scheduler or a cron-triggered endpoint.
- Zod for validation; Vitest/Jest for unit tests; Playwright for a few end-to-end tests.
- Deployable to Vercel (or similar) with environment variables documented in `.env.example`. No secrets committed.

## Database (starting point; refine it)

`profiles` (user, role), `clients`, `client_types`, `compliance_types` (name, due_day, frequency), `type_compliances` (which compliances apply to which type), `filings` (client, compliance, period, due_date, status, filed_at, filed_by, ack_no, override_reason), `reminders` (filing or payment, message, channel, sent_by, sent_at), `templates`, `bills`, `receipts`, `vault_entries` (client, label, encrypted_username, encrypted_password, iv), `audit_log`.

## Importing the old data

1. Write a one-time import script that reads the Google Sheet (via exported CSV files that I will put in `/import`, not via live credentials) and creates clients, mobile numbers, types, GSTIN, monthly statuses and payment balances.
2. **Do not import any passwords into plain database columns.** Import portal usernames and passwords only into the encrypted vault, in a separate step I run on purpose, and warn me to delete the CSVs afterwards.
3. Produce an import report: rows read, rows created, rows skipped and why (blank names, duplicate firm names, bad phone numbers).

## Quality bar

- Mobile first (360px wide), big tap targets, fast. Hindi text must render correctly.
- Dates in `Asia/Kolkata`; display as 11 Dec 2026.
- Accessible colours: red for overdue or today, orange for tomorrow, yellow for two days, green for filed, never colour alone (also show text).
- Tests: unit tests for due-date generation (month ends, February, leap years, weekends and holidays are shown but not auto-shifted), role permissions (staff cannot read payments or the vault, verified at the database level), phone-number normalisation, message placeholder filling.
- README with setup, environment variables, how to run the daily job locally, and how to back up the database.
- No real client data, phone numbers or passwords in the repository, tests or screenshots.

## Phases

1. **Plan and scaffold**: stack, schema, auth with Owner/Staff roles, row-level security, empty app shell with bottom navigation (Today, Clients, Remind, Payments, More). Stop for my approval.
2. **Clients and compliance engine**: clients CRUD, types, rules, automatic filing generation, Today screen, mark filed, overdue logic, tests.
3. **Reminders and templates**: queue, templates, click-to-send WhatsApp links, sent log, daily job.
4. **Payments and vault**: ledger, outstanding totals, payment reminders, encrypted vault with reveal logging, audit log.
5. **Import and go-live**: CSV import, import report, PWA install check, backups, deployment guide. Plan a one-month period where the app and the Sheet run side by side before the old scripts are retired.

Start with the plan for phase 1.
