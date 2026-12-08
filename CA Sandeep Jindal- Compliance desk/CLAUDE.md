# Compliance Desk – Project Blueprint

> This file tells Claude Code what we are building. Read it fully before every task.
> The owner is a Chartered Accountant (not a professional programmer) building this as the
> capstone project for ICAI's AICA Level 2 course. Explain things in simple English.

---

## 1. What the app is

**Compliance Desk** is a compliance calendar, task tracker and client-reminder app for a
CA firm. It runs on ONE office Windows PC (the "server") and staff open it in their web
browser from any computer on the office LAN (e.g. `http://192.168.1.10:5000`).
Nothing is installed on staff computers. The app is never exposed to the internet.

Main jobs:
1. Keep a master list of clients and which compliances apply to each.
2. Generate every due date automatically (standard date + revised date when extended).
3. Assign tasks to staff and track status.
4. Draft "documents required" emails to clients from templates and send via Gmail.
5. Remind staff before deadlines (email) and alert them of special tasks (WhatsApp click-to-send).
6. Protect the software with a licence so it only runs where the owner has authorised it.

---

## 2. Tech stack (do not change without asking)

| Purpose | Choice |
|---|---|
| Language | Python 3.12+ on Windows 10/11 |
| Web framework | Flask, server-rendered Jinja2 templates |
| Front end | Plain HTML + CSS + a little vanilla JavaScript. No React, no npm, no build step |
| Database | SQLite (single file `data/compliance.db`), accessed with Python's `sqlite3` module |
| LAN server | Waitress (`waitress-serve`) – not the Flask dev server in production |
| Scheduler | APScheduler (daily reminders, backups, inbox polling) |
| Excel | openpyxl |
| Word | python-docx (reads tables from .docx) |
| Passwords | `werkzeug.security` (hash + check) |
| Licence | `cryptography` (Ed25519 signatures) |
| Secrets/config | `python-dotenv` reading a `.env` file |
| Tests | pytest |
| Packaging | PyInstaller (one-folder build) |

Keep dependencies to this list. If something else seems needed, ask first and explain why.

---

## 3. Folder structure

```
compliance-desk/
├── CLAUDE.md
├── README.md
├── requirements.txt
├── .env                  # secrets – NEVER commit
├── .env.example          # same keys, dummy values – commit this
├── .gitignore
├── run.py                # starts the app (Waitress on 0.0.0.0:5000)
├── app/
│   ├── __init__.py       # create_app()
│   ├── db.py             # connection, schema creation, migrations
│   ├── schema.sql
│   ├── auth.py           # login, logout, roles, decorators
│   ├── licensing.py      # licence verification
│   ├── setup_wizard.py
│   ├── clients.py        # client master + bulk import
│   ├── duedates.py       # due-date rules engine
│   ├── tasks.py
│   ├── dashboard.py
│   ├── emails.py         # templates, Gmail SMTP, email-to-task (IMAP)
│   ├── whatsapp.py       # wa.me click-to-send links
│   ├── backup.py         # Google Drive backup
│   ├── scheduler.py
│   ├── templates/        # Jinja2 HTML
│   └── static/           # css/, js/, img/
├── data/                 # compliance.db, uploads – NEVER commit
├── mockups/              # screenshots of the approved designs
├── tests/
└── tools/                # helper scripts (NOT the licence generator – see §10)
```

`.gitignore` must include: `.env`, `data/`, `*.db`, `venv/`, `__pycache__/`, `build/`, `dist/`,
`*.key`, `private_key*`, `backups/`.

---

## 4. Design system (match the mockups in `/mockups`)

- Look: colourful and vibrant, clean, rounded cards (radius 16–18px), generous spacing.
- Fonts: "Plus Jakarta Sans" for headings, "Inter" for body (bundle the font files in
  `static/fonts/` so the app works without internet; fall back to system-ui).
- Page background `#F3F5FB`; cards white with border `#E4E7F5`; main text `#1E1B3A`;
  secondary text `#55527A`.
- Sidebar: deep indigo `#1E1B4B`, active item `#4F46E5`. Primary button `#4F46E5`.
- Module colours (used for dashboard boxes, calendar marks, topic pills, badges):

| Module | Colour |
|---|---|
| GST returns | `#0F766E` |
| TDS returns | `#1D4ED8` |
| Income tax returns | `#7E22CE` |
| Advance tax | `#047857` |
| Tax audits | `#C2410C` |
| Statutory audits | `#BE185D` |
| GST notices | `#B91C1C` |
| Income tax notices | `#FBBF24` background with dark text `#1E1B3A` |
| WhatsApp actions | `#15803D` |

- Text on coloured backgrounds must meet 4.5:1 contrast. Buttons at least 44px tall.
- Every page must also work on a narrow screen (sidebar stacks on top, tables scroll sideways).

---

## 5. Users and roles

- **Admin** (no fixed limit, set in setup wizard; at least one required): everything – settings,
  users, licence, clients, rules.
- **Manager**: all clients and tasks, can assign tasks, cannot change settings/licence/users.
- **Partner (view only)**: dashboards and reports only.
- **Staff** (no fixed limit): sees and updates own tasks; can draft client emails for own clients.
- There is NO hard-coded cap on the number of admins or staff. The only limit on users is the
  "max users" value in the licence (§10), which the owner sets per firm.
- No self-registration. Only an admin creates accounts. Passwords hashed. Session timeout 8 hours.
- Every action that changes data is written to an `audit_log` table (who, what, when).

---

## 6. Database tables (starting point – refine as needed)

- `firm` – name, frn, gstin, pan, email, phone, address, start_fy
- `users` – id, name, email, whatsapp, role, designation, password_hash, active
- `modules` – id, name, colour, enabled, is_custom, sort_order (the dashboard boxes)
- `compliance_rules` – id, module_id, name (e.g. "GSTR-3B monthly"), frequency
  (monthly/quarterly/yearly/one-off), rule for standard due date, applies_to (client types),
  needs_verification flag
- `due_date_overrides` – rule_id, period, original_date, revised_date, notification_ref, entered_by
- `clients` – id, name, type (individual/HUF/firm/LLP/company/trust), pan, gstin, email,
  mobile, contact_person, assigned_user_id, active
- `client_compliances` – client_id, rule_id (which rules apply to which client)
- `tasks` – id, client_id (nullable for internal tasks), rule_id (nullable), module_id, title,
  period, original_due, revised_due, assigned_to, created_by, status
  (Pending / Awaiting data / In progress / Filed / Closed), remarks, is_special
- `email_templates` – topic, subject template, opening lines per tone, document checklist
- `email_log` – to, subject, body, sent_at, sent_by, task_id
- `notices` – client_id, module (GST/IT), reference no., section, date received,
  reply due date, hearing date, status (link to tasks)
- `settings` – key/value (reminder days, backup folder, backup time, etc.)
- `licence` – stored licence text + last verified time
- `audit_log`

The effective due date of a task = `revised_due` if present, else `original_due`.

---

## 7. Due-date engine (`duedates.py`)

- Rules live in the `compliance_rules` table, seeded on first run, editable by admin.
- When a client is added or the year rolls over, generate tasks for every applicable rule.
- When an admin enters a revised date (CBIC/CBDT extension), all matching open tasks update,
  the dashboard shows "Original: X → Revised: Y", and the change is logged.
- Default seed rules (owner MUST verify against current CBIC/CBDT notifications; mark all
  seeded rules `needs_verification = 1` until the admin ticks them as checked):

| Rule | Standard due date |
|---|---|
| GSTR-1 (monthly) | 11th of next month |
| IFF (QRMP, optional) | 13th of next month (months 1 & 2 of quarter) |
| GSTR-3B (monthly) | 20th of next month |
| GSTR-3B (QRMP) | 22nd or 24th of month after quarter, depending on state |
| GSTR-9 annual return | 31 December after the financial year |
| TDS/TCS payment | 7th of next month; March deductions by 30 April |
| TDS quarterly returns (24Q/26Q) | 31 Jul, 31 Oct, 31 Jan, 31 May |
| TCS quarterly return (27EQ) | 15 Jul, 15 Oct, 15 Jan, 15 May |
| Advance tax | 15 Jun, 15 Sep, 15 Dec, 15 Mar |
| ITR-1 / ITR-2 (non-audit) | 31 July |
| ITR-3 / ITR-4 and other non-audit business/profession cases | 31 August (from AY 2026-27) |
| Tax audit report | 30 September |
| ITR – audit cases | 31 October |
| ITR – transfer pricing cases | 30 November |
| Belated return | 31 December |
| Revised return | 31 March (from AY 2026-27) |

- Note: the Income-tax Act, 2025 applies from tax year 2026-27 (1 April 2026). Use
  "Tax year" wording for periods from 2026-27 and "AY" for older years; keep section numbers
  out of the rules engine (store them only as free text on notices).
- Statutory audits and notices have no standard date: they are created manually with a
  target or reply date.
- Write pytest tests for the engine (month-end, quarter mapping, March special case, overrides).

---

## 8. Screens (see `/mockups`)

1. **Licence activation** – shown when no valid licence exists (see §10).
2. **Setup wizard** (first run only) – 6 steps: Firm details → Partners & admins (any number,
   access level each, at least one Admin) → Staff (any number, counter "x staff added", add row,
   Excel import) →
   Dashboard boxes (toggle modules + add custom box + "show original and revised dates") →
   Email, WhatsApp & backup (Gmail address + app password + "send test email", country code,
   Drive backup folder & time, reminder days chips 15/7/3/1/0) → Finish summary.
3. **Login**.
4. **Dashboard** – greeting + date; one coloured box per enabled module showing open count,
   due this week, overdue; "+ Add a box"; status strip (filed this month, in progress,
   awaiting client data, overdue); "Due in the next 7 days" table with original/revised date
   and "Email client" button; month calendar with coloured deadline marks; Special tasks
   panel with "+ Assign" and WhatsApp status; Staff workload bars.
5. **Clients** – list, search (name/PAN/GSTIN), add/edit, choose applicable compliances.
6. **Bulk import** – upload Excel (.xlsx) or Word (.docx with a table); download template;
   map columns; preview with errors flagged (bad PAN/GSTIN format, duplicates by PAN/GSTIN,
   missing email); import only after confirmation. Tally import is optional/future.
7. **Calendar** – month view of all deadlines, filter by module/staff.
8. **Tasks** – filterable list, status updates, remarks, bulk status change.
9. **Email to client** – client + period, topic pills (Tax audit, ITR, Statutory audit,
   Advance tax, GST notice reply, IT notice reply, GST return data), document checklist with
   select all + add custom item, tone (First request / Gentle reminder / Urgent), reply-by
   date; live draft preview (To, Cc assigned staff, Subject, body); buttons: Send email,
   Save as Gmail draft, Share on WhatsApp, Copy text. Never send without the user clicking Send.
10. **Notices** – GST and IT notices register with reply/hearing dates.
11. **Reports** – export tasks/status to Excel.
12. **Settings** – firm, users, modules, rules & revised dates, templates, email, backup, licence.

---

## 9. Integrations

- **Gmail sending**: SMTP `smtp.gmail.com:587` with STARTTLS, using a Gmail App Password
  stored in `.env` (`GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`). Never hard-code it, never log it.
- **WhatsApp (option 1, click-to-send)**: build `https://wa.me/<countrycode+number>?text=<url-encoded message>`
  and open it in a new tab. The user presses Send in WhatsApp. Used when a special task is
  assigned and for "Share on WhatsApp" on client emails. No WhatsApp API.
- **Email-to-task**: every 5 minutes poll the office inbox via IMAP (`imap.gmail.com`) for
  unread mails from admin/manager addresses whose subject starts with `TASK`, e.g.
  `TASK @Neha Bank reco – Mehta Textiles – 4 Dec`. Parse assignee, title, client (fuzzy match),
  due date; create the task; reply to the sender with a confirmation; mark the mail read.
  Ignore mails from any other sender.
- **Google Drive backup**: use the "Google Drive for desktop" synced folder on the server PC
  (e.g. `G:\My Drive\Compliance Desk Backups`). Daily, make a safe copy with SQLite's backup
  API to a dated file there; keep the last 30. The LIVE database stays in `data/`, never
  inside the Drive folder.
- **Tally (optional, future)**: import party ledgers as clients.

---

## 10. Licensing (owner-only authorisation)

Goal: the software runs only on computers the owner has authorised, and only until the expiry
date the owner sets.

- **Licence generator** – a separate script `license_generator.py` that lives ONLY on the
  owner's personal computer, in a folder OUTSIDE this project, and is never committed or
  packaged. On first use it creates an Ed25519 key pair; the private key stays on the owner's
  computer (back it up offline). It takes: Machine ID, firm name, expiry date, max users
  (default 24) and outputs a `licence.key` file (JSON payload + base64 signature).
- **In the app** (`licensing.py`) – only the PUBLIC key is embedded. On startup and once a
  day the app checks: signature valid, Machine ID matches this PC, not expired, active users
  ≤ max users. Machine ID = SHA-256 of Windows `MachineGuid` (registry
  `HKLM\SOFTWARE\Microsoft\Cryptography`) + PC name, shown as a short code like `CD-7F3A-91B2-...`.
- **Activation screen** – if the licence is missing/invalid/expired, every page redirects to
  it. It shows the Machine ID (with a Copy button) and an upload box for `licence.key`.
- 15 days before expiry, show a banner to admins. Never delete data when a licence expires;
  just block use until renewed.
- Staff cannot use the app without an account created by an admin (see §5), and copying the
  program folder to another PC fails because the Machine ID will not match.
- Be honest in docs: this deters copying and unauthorised use; a determined expert could still
  reverse-engineer a Python program. Add a copyright notice in the footer and README.

---

## 11. Security and privacy rules

- Bind Waitress to the LAN (`0.0.0.0:5000`) and document opening port 5000 in Windows Firewall
  for **Private** networks only.
- CSRF token on every form; parameterised SQL only (never string-format SQL).
- Validate PAN (`AAAAA9999A`) and GSTIN (15 chars, state code + PAN + entity + Z + checksum).
- Use dummy client data only during development and the capstone demo.
- Uploaded files go to `data/uploads/` and are deleted after import.

---

## 12. How to work with the owner

- Build ONE phase at a time (phases are in `PROMPTS.md`). Do not jump ahead.
- Before writing code for a phase, give a short plan (files to create/change) and wait for "go".
- After each phase: explain in simple English what was built, give exact steps to test it in
  the browser, and suggest a Git commit message.
- When an error occurs, explain the cause in one or two sentences, then fix it.
- Keep functions small and add short comments explaining the "why" – the owner must be able to
  explain the code to evaluators.
- Ask before deleting files, changing the database structure, or adding a dependency.
- Never put secrets in code, never commit `.env`, the database or any key file.
