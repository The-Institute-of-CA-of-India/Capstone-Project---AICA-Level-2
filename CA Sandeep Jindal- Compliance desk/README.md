# Compliance Desk

**A compliance calendar, task tracker and client-reminder system for a Chartered Accountant firm.**
Capstone project for ICAI's AICA Level 2 course.

Compliance Desk runs on **one office PC** (the "server"). Partners and staff open it in their web
browser from any computer on the office network, e.g. `http://192.168.29.10:5000`. Nothing is
installed on their computers, and the app is never exposed to the internet.

> Copyright © Compliance Desk. All rights reserved. Licensed for use only by the authorised firm.

---

## What it does

| | |
|---|---|
| **Clients** | Client master with PAN / GSTIN validation (including the GSTIN check digit), and a checklist of the compliances each client needs. Bulk import from Excel or Word with column matching and an error-flagged preview. |
| **Due dates** | Every due date is generated automatically from 17 standard rules (GST, TDS/TCS, advance tax, ITR, tax audit) – monthly, quarterly, QRMP 22nd/24th by state, the March TDS case, year-end items. When CBIC/CBDT extend a deadline, the admin enters the revised date **once** and every open task moves, showing *Original → Revised*. |
| **Tasks** | Each deadline becomes a task assigned to the client's staff member. Filters, status updates, remarks, bulk changes, one-off tasks. Staff see only their own work. |
| **Dashboard** | A coloured box per area of work (open / due this week / overdue), a status strip, "Due in the next 7 days", a month calendar with coloured marks, special tasks and staff workload – every number is a link to the matching task list. |
| **Client emails** | "Documents required" emails from 7 templates (topic, checklist, tone, reply-by date) with a live preview; send through Gmail, save as a Gmail draft, share on WhatsApp or copy. A **test mode** sends everything to one address while trying the app. |
| **Reminders** | Each morning every staff member gets one email listing their tasks due soon and anything overdue. |
| **Special tasks** | One-off work assigned with a WhatsApp click-to-send alert to the staff member. Admins and managers can also create tasks by sending an email whose subject starts with `TASK @Name …`. |
| **Notices** | Register of GST and Income-tax notices; each has a task that follows the next date (reply, then hearing). |
| **Reports** | Summaries by box and by staff (open, overdue, filed on time / late) and Excel downloads of tasks, notices and clients. |
| **Safety** | Logins with roles, an activity log of every change, a daily backup to Google Drive with a safe restore, and a licence that ties the program to the authorised PC. |

### Who can do what

| Role | Can |
|---|---|
| **Admin** | Everything, including Settings, users and the licence. At least one is required. |
| **Manager** | All clients and tasks, assign work, import clients, notices, reports. No settings. |
| **Partner (view only)** | Dashboard and reports. |
| **Staff** | Their own clients and tasks; update status and remarks; email their own clients. |

There is no fixed limit on admins or staff; the only limit is the licence's "max users".

---

## Technology

| Purpose | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Readable, widely taught, large standard library |
| Web framework | Flask with Jinja2 templates | Small and easy to explain; pages are built on the server |
| Front end | Plain HTML, CSS and a little JavaScript | No build step; works in any browser |
| Database | SQLite (one file: `data/compliance.db`) | No database server to install or maintain |
| Office web server | Waitress | Production-quality, works well on Windows |
| Background jobs | APScheduler | Daily reminders, daily backup, 5-minute inbox check |
| Excel / Word | openpyxl / python-docx | Import and export |
| Passwords | werkzeug.security | Salted password hashing |
| Licence | cryptography (Ed25519) | Digital signatures |
| Settings / secrets | python-dotenv (`.env` file) | Keeps secrets out of the code |
| Tests | pytest | 268 automatic tests |
| Packaging | PyInstaller (one-folder) | Double-click `Compliance Desk.exe` |

Gmail is used through its standard SMTP (sending) and IMAP (drafts, email-to-task) services with
an App Password. WhatsApp uses click-to-send links (`wa.me`) – nothing is sent without a person
pressing Send.

---

## How it fits together

```
 Office PCs (browser) ──►  Compliance Desk.exe on the server PC
                             │
                             ├─ Waitress web server (port 5000, office network only)
                             │    └─ Flask app: before every page it checks
                             │         1 CSRF token  2 licence  3 setup done  4 logged in  5 role / user limit
                             │
                             ├─ Screens (one Python file each): clients, tasks, dashboard, email, notices,
                             │    reports, settings …  ──►  SQLite database (data/compliance.db)
                             │
                             ├─ Due-date engine (duedates.py): rules ──► periods ──► due dates ──► tasks
                             │
                             └─ Background jobs (APScheduler)
                                  ├─ 09:00 reminder emails  ──► Gmail (SMTP)
                                  ├─ every 5 min: TASK emails ◄── Gmail (IMAP)
                                  ├─ 20:00 backup ──► Google Drive for desktop folder
                                  └─ 00:05 licence check
```

A longer explanation in plain words, with likely evaluator questions and answers, is in
[docs/architecture-explained.md](docs/architecture-explained.md).

### Folder layout

```
app/                  the application (one file per screen or job)
  __init__.py         create_app(): settings, screens, the checks before every page
  db.py, schema.sql   database connection, tables and automatic upgrades
  auth.py, users.py   login, roles, user management;  audit.py = activity log
  licensing.py        licence checks and the Activation screen
  setup_wizard.py     first-run wizard
  clients.py, client_import.py, duedates.py, tasks.py, dashboard.py, notices.py, reports.py
  emails.py, email_screen.py, email_settings.py, email_tasks.py, whatsapp.py
  reminders.py, special_tasks.py, backup.py, scheduler.py, …
  templates/, static/ HTML pages, CSS, JavaScript, bundled fonts
tests/                automatic tests (pytest)
tools/                dummy-data maker, exe builder, start-with-Windows scripts
docs/                 installation guide, architecture explained
launcher.py           what "Compliance Desk.exe" runs
run.py                start from source (development / office)
compliance_desk.spec  PyInstaller recipe
mockups/              the approved screen designs
```

---

## Setting it up

### For development (from source)

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then put a long random value in SECRET_KEY
python run.py dev               # http://127.0.0.1:5000 (this PC only, auto-reloads)
```

On first start the app asks for a **licence** (see below), then runs the **setup wizard**
(firm, admins, staff, dashboard boxes, Gmail, backup).

Test data: `python tools\make_dummy_clients.py` creates `data\dummy_clients.xlsx` with 25 fictional
clients (all PANs start with `ZZZ`, emails use `example.com`) plus 4 problem rows to see the import
checks at work. Import it from **Clients → Bulk import**.

### Tests

```powershell
python -m pytest            # 268 tests, about 5–8 minutes
```

No test sends real email or touches the real database: Gmail is replaced by pretend functions,
each test uses its own temporary database, and "today" is fixed to a known date where it matters.

### For the office (packaged program)

```powershell
python tools\build_exe.py   # builds dist\Compliance Desk\ and checks no secrets are inside
```

Copy `dist\Compliance Desk\` to the server PC and double-click **Compliance Desk.exe**. Fixed IP
address, firewall (Private networks only), opening from other PCs, starting with Windows and updates
are all covered step by step in **[docs/installation-guide.md](docs/installation-guide.md)**.

**Starting and stopping:** Compliance Desk runs in the background with no window of its own; the
browser tab is only a screen, so closing the browser does not stop it. To stop it, use
**Settings → Server → Stop Compliance Desk** (Admin) or double-click **Stop Compliance Desk.bat** in the
program folder, then check that `http://127.0.0.1:5000` no longer opens. Settings → Server also shows
the address for other office PCs. Details: installation guide, section 3.

---

## How licensing works

1. The owner keeps a separate program, `license_generator.py`, **outside this project** with an
   **Ed25519 key pair**. The private key is protected by a passphrase and never leaves the owner's computer.
2. On a client's PC, Compliance Desk shows a **Machine ID** – a fingerprint (SHA-256) of the Windows
   installation ID and the PC name, e.g. `CD-3978-8A8A-9E47-1034`.
3. The owner makes a `licence.key` for that Machine ID with the firm name, expiry date and maximum users.
   The details are **digitally signed** with the private key.
4. The app contains only the **public** key. It can **check** a signature but cannot **make** one.
   At start-up and every day it checks: the signature is genuine, the Machine ID is this PC's,
   the licence has not expired, the clock has not been turned back, and active users ≤ the maximum.
5. Without a valid licence every page shows the Activation screen. **Data is never deleted**;
   backups continue. Admins see a renewal reminder 15 days before expiry.

Changing anything in `licence.key` (e.g. typing a later expiry date) breaks the signature, and
copying the program folder to another PC fails because the Machine ID is different.

**Honest limits:** this deters copying and unauthorised use. A determined expert could still
reverse-engineer or modify a Python program; licensing like this raises the effort, nothing more.

---

## Security notes

- **Office network only:** Waitress listens on port 5000; Windows Firewall allows it on *Private*
  networks only. No port forwarding – the app is never on the internet.
- **Logins:** no self-registration; only admins create accounts. Passwords are stored as salted
  hashes, temporary passwords must be changed at first login, 5 wrong tries lock the account for
  15 minutes, sessions end after 8 hours.
- **Roles** are checked on the server for every page, not just hidden in the menu.
- **CSRF token** on every form; **parameterised SQL** everywhere (user input is never written into SQL text).
- **Activity log** of every change: who, what, when.
- **Secrets** (secret key, Gmail App Password) are only in `.env` on the server, never in the code,
  the database or Git. Email-to-task only accepts mail that Gmail confirms really came from an Admin
  or Manager.
- **Uploads** go to `data/uploads/` and are deleted straight after reading.
- **Backups:** a checked copy of the database goes to Google Drive daily (newest 30 kept); restore
  needs typing RESTORE and first saves a safety copy.
- Only **dummy data** is used for development and the capstone demo.

---

## Limitations

- One server PC; if it is off, nobody can use the app (backups protect the data, not availability).
- WhatsApp is click-to-send: the app cannot see whether a message was delivered or read.
- Email-to-task understands one fixed subject format.
- Due-date rules must be checked by the firm against current CBIC/CBDT notifications (all seeded
  rules start as "needs checking"); changing a rule's date pattern needs a code change.
- Only Gmail is supported for sending and receiving.
- Licensing deters copying but is not tamper-proof (see above).
- Designed for one firm on one office network, in English.

## Future scope

- **WhatsApp Business API** – two-way messages, delivery/read status, automatic reminders on WhatsApp.
- **Tally import** – bring party ledgers in as clients.
- **Mobile view** – a phone-friendly layout or an installable web app for staff on the move.
- Client portal for clients to upload documents against each checklist item.
- Pull extensions and new due dates directly from CBIC/CBDT announcements.
- Time-sheets and billing linked to tasks; multi-branch firms.
- Other email providers (Outlook / Microsoft 365).

---

## About this project

Built by the owner, a Chartered Accountant, as the capstone project for ICAI's AICA Level 2 course,
**with the help of an AI coding assistant (Claude Code)**. The design, requirements and every phase
were directed and reviewed by the owner; the phase-by-phase plan is in `PROMPTS.md` and the project
brief in `CLAUDE.md`.
