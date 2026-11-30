# 📊 NFRA Audit Quality Dashboard

> A single-file, interactive, ultra-modern dashboard for managing audit quality checklists, tracking NFRA compliance, generating working-paper reports (Word / PDF / HTML) with embedded analytics, emailing reports directly, and importing/exporting the checklist catalogue as JSON.

**Version:** 1.2.0
**Language:** Python 3.10+
**Framework:** Streamlit
**Storage:** SQLite (local file)
**Author:** Internal Audit Firm — Quality & Risk Management
**License:** Internal use only (see Disclaimer)
**File:** `nfra_dashboard_v2.py`

---

## 📖 Table of Contents

1. [Overview](#-overview)
2. [What's New in v1.2](#-whats-new-in-v12)
3. [Key Features](#-key-features)
4. [Project Structure](#-project-structure)
5. [Role Permission Matrix](#-role-permission-matrix)
6. [Prerequisites](#-prerequisites)
7. [Installation — Step-by-Step](#-installation--step-by-step)
8. [First Run & Admin Login](#-first-run--admin-login)
9. [Using the Dashboard](#-using-the-dashboard)
10. [NFRA 2025-26 Circulars & Checklist Items](#-nfra-2025-26-circulars--checklist-items)
11. [Report Generation](#-report-generation)
12. [Auto-Email Delivery](#-auto-email-delivery)
13. [JSON Import/Export (Catalogue)](#-json-importexport-catalogue)
14. [Data & Audit Trail](#-data--audit-trail)
15. [Running Again / Maintenance](#-running-again--maintenance)
16. [Troubleshooting](#-troubleshooting)
17. [Deployment Options](#-deployment-options)
18. [Security Notes](#-security-notes)
19. [FAQ](#-faq)
20. [Disclaimer](#-disclaimer)

---

## 🎯 Overview

The **NFRA Audit Quality Dashboard** is a self-contained Python application built with **Streamlit** that helps an audit firm prepare for **NFRA (National Financial Reporting Authority)** quality reviews. It consolidates:

- **Audit quality checklists** mapped to NFRA reference codes — **31 items** (18 baseline + 13 from the 2025-26 circulars)
- **Client management** with role-based add/delete rights and automatic checklist seeding
- **Real-time analytics** that update automatically per client
- **Working-paper report generation** in **Word (.docx)**, **PDF**, and **HTML** — each containing **4–5 embedded charts as evidentiary proof**
- **Auto-email delivery** of reports via SMTP, with attachment
- **JSON import/export** of the checklist catalogue — add new circulars **without touching code**
- **Role-based access control** across five user types
- **Mandatory first-login password change** with auto-generated initial passwords
- **Full audit trail** of every login, change, report generation, email, and sync

The entire application ships as **one Python file** (`nfra_dashboard_v2.py`) with zero external services required — everything runs locally, storing data in a single SQLite file (`nfra_audit.db`).

---

## 🆕 What's New in v1.2

| Change | Detail |
|---|---|
| **NFRA 2025-26 items** | 13 new checklist items auto-added from 4 circulars (Dec 2025 – Nov 2026) |
| **Persistent circular register** | New `nfra_circulars` table with seeded circulars |
| **Master catalogue table** | New `checklist_catalogue` — single source of truth for all checklist items |
| **Auto-sync on new client** | New clients automatically get **all 31 items** from the catalogue |
| **One-click sync button** | Push catalogue items to all existing clients (idempotent, never overwrites) |
| **JSON export** | Download entire catalogue as a JSON file |
| **JSON import** | Upload new items via JSON — no code change needed to add future circulars |
| **Auto-email delivery** | Send reports via SMTP directly from the Reports page |
| **SMTP Settings page** | Configure email once, persisted in DB (or via `.env`) |
| **5th report chart** | New "NFRA 2025-26 New Items Compliance" chart added to reports |
| **🆕 badge** | Visual marker on all 2026-introduced items across UI and reports |
| **Source Circular column** | Every checklist item and report row shows its source circular |
| **pandas `item` collision fix** | All pandas column access uses bracket notation — no `r.item` errors |

---

## ✨ Key Features

| Feature | Description |
|---|---|
| **Single-file deployment** | All logic in `nfra_dashboard_v2.py` — easy to copy, audit, version-control |
| **5-tier RBAC** | Admin, Senior Partner, In-charge Partner, Article Clerk, Data Administrator |
| **Auto-generated initial passwords** | Every new user gets a cryptographically random password, forced to change on first login |
| **Salted SHA-256 password storage** | No plaintext passwords ever stored |
| **31-item audit quality checklist** | 18 baseline + 13 from NFRA 2025-26 circulars, auto-seeded per client |
| **Persistent circular register** | Track NFRA circulars with issued date, summary, and incorporation status |
| **Auto-updating analytics** | Pie, bar, comparison, gauge, and new-items charts update instantly per client |
| **Multi-format reports** | Word, PDF, and HTML with **4–5 embedded charts** per report |
| **Working-paper evidence** | Every report includes figure captions and sign-off lines |
| **Auto-email delivery** | Send any generated report via SMTP with attachment |
| **JSON catalogue** | Export the full catalogue, edit, and re-import — add circulars without code changes |
| **Auto-sync on new client** | New clients get every catalogue item — baseline + 2026 + imported |
| **One-click catalogue sync** | Push missing catalogue items to all existing clients |
| **Audit trail** | Every action (login, user creation, checklist update, report generation, email, sync, import) is logged |
| **NFRA Updates log** | Circular tracking with "Pending / Incorporated / Under Review" statuses |
| **Scrollable UI** | Vertical and horizontal scrollbars at every level |
| **Colourful, modern design** | Gradient headers, metric cards, custom CSS |
| **No external DB server** | SQLite — just a file, no installation required |
| **Kaleido fallback** | If chart export libraries fail, reports still generate with a placeholder |

---

## 🗂 Project Structure
nfra_dashboard/
├── nfra_dashboard_v2.py # Complete application (single file)
├── nfra_audit.db # SQLite database (auto-created on first run)
├── README.md # This file
├── .env # (Optional) SMTP credentials for auto-email
└── venv/ # Python virtual environment

text

**Important:** Never delete `nfra_audit.db` unless you intend to lose **all** data (users, clients, checklists, circulars, catalogue, audit logs, SMTP settings).

**Backup:** Always back up `nfra_audit.db` before upgrading or making schema changes.

---

## 🛡 Role Permission Matrix

| Module | Admin | Senior Partner | In-charge Partner | Article Clerk | Data Administrator |
|---|---|---|---|---|---|
| **Clients** | CRUD | CRUD | R | R | R |
| **Checklist** | CRUD | CRUD | CRU | RU | R |
| **Users** | CRUD | R | R | – | R |
| **NFRA Updates** | CRUD | CRUD | R | R | CRUD |
| **Reports** | CRUD | CRUD | CR | R | CR |
| **Settings (SMTP)** | CRUD | R | R | – | R |

**Legend:** `C` = Create, `R` = Read, `U` = Update, `D` = Delete, `–` = No access

**Special gates:**
- **Client deletion** is restricted to the **Senior Partner only** (not even Admin can delete clients).
- **User creation** is restricted to **Admin only**.
- **Role and active-status changes** are restricted to **Admin only**.
- **SMTP settings modification** is restricted to **Admin only** (others can read).

---

## 🧰 Prerequisites

Before installing, ensure you have:

- **Python 3.10 or newer** (Python 3.11/3.12/3.13/3.14 tested)
- **pip** (comes with Python)
- **Terminal / Command Prompt** access
- **~200 MB free disk space** (mostly for dependencies)
- **Internet connection** for the one-time pip install
- *(Optional for email)* An SMTP account — Gmail, Outlook, Office 365, or your firm's mail server

**No database server, web server, or Docker required.**

---

## 🚀 Installation — Step-by-Step

### Step 1 — Verify Python

Open a terminal (Command Prompt on Windows, Terminal on macOS/Linux):

```bash
python --version
Expected: Python 3.10.x or higher. If not installed:

Windows: https://www.python.org/downloads/ — tick "Add Python to PATH" during install

macOS: brew install python

Linux: sudo apt install python3 python3-pip python3-venv -y

On macOS/Linux, you may need python3 instead of python.

Step 2 — Create project folder
bash
# Windows
mkdir C:\Users\<YourName>\nfra_dashboard
cd C:\Users\<YourName>\nfra_dashboard

# macOS / Linux
mkdir -p ~/nfra_dashboard
cd ~/nfra_dashboard
Step 3 — Save the files
Place these in the folder:

nfra_dashboard_v2.py — the application code

README.md — this file

Ensure the .py file starts with a Python docstring ("""…""") or import streamlit as st, not with interpreter output like Python 3.14.8 .... If you see that banner in line 1, delete that line.

Step 4 — Create a virtual environment
bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python3 -m venv venv
source venv/bin/activate
You'll know it worked when your prompt is prefixed with (venv).

Step 5 — Install dependencies
bash
pip install streamlit pandas plotly python-docx reportlab kaleido python-dotenv
Dependency purpose
Package	Purpose
streamlit	Web UI framework
pandas	DataFrame operations on SQLite tables
plotly	Interactive charts
python-docx	Word (.docx) report generation
reportlab	PDF report generation
kaleido	Export Plotly charts as PNG images
python-dotenv	(Optional) Load SMTP credentials from .env
Step 6 — Verify installation
bash
pip list
You should see all packages listed. Optionally:

bash
streamlit --version
🔑 First Run & Admin Login
Launch the app
bash
streamlit run nfra_dashboard_v2.py
You'll see:

text
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://192.168.x.x:8501
The browser should open automatically. If not, navigate to http://localhost:8501.

Get the initial admin password
On the very first launch (when nfra_audit.db doesn't exist yet), the terminal prints:

text
>>> INITIAL ADMIN PASSWORD: Xk9$mP2!qR <<<
Copy this password immediately. It is generated cryptographically and never shown again.

Log in and change password
Field	Value
Username	admin
Password	(the generated password from your terminal)
You will be forced to change the password on this first login (minimum 8 characters). This is by design — the initial password is only for bootstrapping.

Forgot the admin password?
Two options:

Delete nfra_audit.db and restart the app — you lose all data but regain a fresh admin with a new initial password.

Log in as any Admin user, go to 👥 Users & Audit Log → 🔑 Reset Password (Admin) → regenerate.

If you're locked out and cannot do either, only option 1 is available.

🧭 Using the Dashboard
Use the sidebar on the left to navigate. Each module is described below.

📈 Dashboard
Top metrics: Total Clients, Items Passed / Failed / Pending, Overall Compliance %

2026 circular tile strip: New Items count, Incorporated count, New-Items Compliance %

Client selector: Pick any client — the pie chart, bar chart, and compliance gauge update instantly

Firm-wide comparison: All clients' status side-by-side

Auto-refresh: No "refresh" button needed — analytics recompute on every selection

🏢 Clients
Add client: Senior Partner, Admin, Data Administrator only

New clients auto-seed with all 31 items from the master catalogue (18 baseline + 13 from 2025-26 circulars)

The audit log records the count of items added

Delete client: Senior Partner only — permanently deletes the client AND its checklist

View all: Table of all clients with industry, engagement type, risk level, partner

✅ Checklist
Select client → filtered list of all 31 NFRA items

Filter by: status (Passed / Failed / Pending), category, and "only new 2025-26 items"

🆕 badge on all 13 items introduced by the 2025-26 circulars

Source Circular column shows which NFRA circular each item originated from

Effective From column shows when each requirement became active

Update item: Admin, Senior Partner, In-charge Partner, Article Clerk

Change status, add remarks

Audit trail captures who and when

📡 NFRA Updates
View all registered circulars — ref, title, issued date, status

One-click sync: Push every catalogue item into every client where missing (never overwrites)

Export Catalogue JSON: Download the full master catalogue

Import Checklist Items (JSON): Upload new items — with option to apply to existing clients immediately

Add Circular: Register a new NFRA circular with ref, title, issued date, summary, status

Master Catalogue preview: See all items currently known to the system

Editable by Admin, Senior Partner, Data Administrator

📄 Reports
Select client → select format (Word / PDF / HTML) → Generate

Download the ready file

Email this report: Send directly to partners / managers / clients via SMTP

Every report includes:

Title page with metadata

Executive summary

4–5 embedded charts as working-paper evidence

Full checklist table with source circular column

Sign-off lines

Each generation and send writes to the audit log

👥 Users & Audit Log
View all users (Admin sees full list; others see their own)

Create user (Admin only) — auto-generates initial password shown once

Update role / active status (Admin only)

Reset password (Admin only) — regenerates initial password, forces change

Audit trail — last 100 actions with timestamps

⚙️ Settings
SMTP email configuration (Admin can edit; others read-only)

Test SMTP connection — send a test email to any address

Settings are persisted in the DB and override environment variables

📡 NFRA 2025-26 Circulars & Checklist Items
The dashboard incorporates the following 4 circulars (Dec 2025 – Nov 2026), each contributing multiple checklist items:

1. NF-22/52/2025 — Core Audit File Mandates (Dec 16, 2025)
Issued under SA 230 / SQC 1. 5 checklist items:

Ref	Requirement
NFRA-NF-22/52/2025-01	60-day assembly of final audit file
NFRA-NF-22/52/2025-02	7-day submission readiness on NFRA requisition
NFRA-NF-22/52/2025-03	Native format integrity (no metadata / formula loss)
NFRA-NF-22/52/2025-04	No post-signoff edits or backdated additions
NFRA-NF-22/52/2025-05	7-year retention (or longer if proceedings ongoing)
2. TCWG Circular (Jan 7, 2026) — Effective Communication with TCWG
2 checklist items:

Ref	Requirement
NFRA-TCWG-2026-01	Substantive documented two-way records with TCWG (incl. Audit Committee)
NFRA-TCWG-2026-02	At least two substantive meetings per year (risks, fraud, internal controls)
3. AQI Guidelines — Audit Quality Inspection (updated Apr 30, 2026)
3 checklist items:

Ref	Requirement
NFRA-AQI-2026-01	90-day remediation plan after inspection findings
NFRA-AQI-2026-02	180-day execution with documented proof
NFRA-AQI-2026-03	Deficiency tracking register maintained
4. Enforcement Status (Nov 2026) — Legislative Update
3 checklist items:

Ref	Requirement
NFRA-ENF-2026-01	Show-cause response readiness
NFRA-ENF-2026-02	SQM 1 / 40 revised standards gap assessment
NFRA-ENF-2026-03	Form NFRA-2 annual return filed
Total: 13 new items, each tagged with the source circular and effective date.

📄 Report Generation — In Detail
Formats supported
Format	Library	File extension	Best for
Word	python-docx	.docx	Editable working papers, internal review
PDF	reportlab	.pdf	Locked evidence, archival, submission
HTML	Built-in	.html	Email-safe, fully self-contained (Base64 images)
What's in every report
Header — Client name, generation timestamp, preparer

Report Information — Industry, engagement type, risk level, partner

Executive Summary — Total items, Passed / Failed / Pending counts, compliance %, plus new-items breakdown

Analytics & Working-Paper Evidence — 4–5 charts:

Figure 1: Status Distribution (pie)

Figure 2: Category-wise Compliance (stacked bar)

Figure 3: Firm-wide Comparison (grouped bar)

Figure 4: Compliance Gauge (single metric)

Figure 5: NFRA 2025-26 New Items Compliance (bar) — appears only if new items exist

Detailed Checklist — All items with current status, remarks, source circular, last updated by

Sign-off block — Prepared by / Reviewed by / Date lines

Chart export
Charts are rendered as PNG images via Plotly's to_image() method, which uses kaleido under the hood. If kaleido is unavailable, the app falls back gracefully and prints a placeholder image — the report still generates successfully.

Tip for Windows users: if kaleido errors, install the version that doesn't require Chrome:

bash
pip install kaleido==0.2.1
✉️ Auto-Email Delivery
After generating a report on the 📄 Reports page, you can email it directly:

Scroll to the ✉️ Email This Report panel below the download button

Enter To (comma-separated), optional Cc, subject, and message

Click 📧 Send Email — the report is attached with the correct MIME type

SMTP configuration — 3 ways
Option A — ⚙️ Settings page (recommended)

Log in as Admin → sidebar → ⚙️ Settings → enter:

SMTP Host (e.g., smtp.gmail.com)

SMTP Port (587 for TLS, 465 for SSL)

SMTP User / From Email

SMTP Password / App Password

From Display Name

Click 💾 Save Settings. Settings are stored in the settings table and persist across restarts.

Option B — Environment variables

Create a .env file in the project folder:

env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your.address@yourfirm.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_NAME=NFRA Audit Dashboard
python-dotenv loads it automatically on startup (already imported in the code).

Option C — Direct environment (no .env)

Set the same variables in your terminal before launching:

bash
# Windows PowerShell
$env:SMTP_HOST="smtp.gmail.com"
$env:SMTP_PORT="587"
$env:SMTP_USER="your@firm.com"
$env:SMTP_PASSWORD="xxx"
streamlit run nfra_dashboard_v2.py
Gmail note
Gmail requires an App Password (not your normal password):

Enable 2FA on your Google account

Visit https://myaccount.google.com/apppasswords

Generate → copy the 16-character password → use it as SMTP_PASSWORD

Audit trail
Every send logs REPORT_EMAIL to the audit trail with recipient list and filename. Failures log REPORT_EMAIL_FAILED with the error message.

📥📤 JSON Import/Export (Catalogue)
Why
So you can add future NFRA circulars without touching the code — just export the current catalogue, edit the JSON, re-import, and the next client creation / sync picks it up automatically.

Export
Sidebar → 📡 NFRA Updates → ⬇️ Download Catalogue JSON button.

Produces a file like nfra_checklist_catalogue_20261130.json:

json
{
  "catalogue": [
    {
      "category": "Core Audit File — 60-Day Assembly",
      "item": "Final audit file assembled and archived within 60 days of the auditor's report date...",
      "nfra_ref": "NFRA-NF-22/52/2025-01",
      "effective_from": "2025-12-16",
      "source_circular": "NF-22/52/2025",
      "is_new": 1
    }
  ],
  "exported_at": "2026-11-30T14:22:00",
  "count": 31
}
Import
Sidebar → 📡 NFRA Updates → 📥 Import Checklist Items (JSON) → upload → 📤 Import.

Behaviour:

New references → added to checklist_catalogue. They become available to new clients and the "Sync to all clients" button.

Existing references → skipped (no overwrite). To change an existing item, update the row in the DB manually or add a version suffix.

Optionally tick "Also apply imported items to all existing clients immediately" to immediately seed them into every client (status = Pending, is_new = 1).

The action is logged as JSON_IMPORT with counts of new vs skipped.

Example — adding a March 2027 circular
Open the exported JSON.

Append:

json
{
  "category": "Fraud Risk — 2027 Update",
  "item": "Fraud risk assessment documented per SA 240 (updated Mar 2027)",
  "nfra_ref": "NFRA-FRD-2027-01",
  "effective_from": "2027-03-15",
  "source_circular": "Fraud Circular 15-Mar-2027",
  "is_new": 1
}
Save + import.

Optionally add a matching circular in the NFRA Updates form so the tracking table shows it — the JSON import handles only checklist items.

🗄 Data & Audit Trail
Storage
All data lives in nfra_audit.db — a single SQLite file in the project folder.

Tables
Table	Contents
users	Usernames, hashed passwords, roles, active status
clients	Client master (name, industry, engagement, risk, partner)
checklist	Per-client checklist items with status, remarks, updater, source circular, effective date, is_new flag
audit_log	Every action across the app with timestamp and username
nfra_circulars	Persistent circular register (ref, title, issued date, summary, status)
checklist_catalogue	Master catalogue of all checklist items (baseline + 2026 + imported)
settings	SMTP and other key-value configuration
Backup
Simply copy nfra_audit.db to a safe location. To restore, replace the file and restart the app.

Reset
To wipe all data and start fresh: delete nfra_audit.db and restart. You'll get a new admin password.

Audit trail coverage
The following events are logged automatically:

LOGIN, LOGOUT

PASSWORD_CHANGE, PASSWORD_RESET

USER_CREATE, USER_UPDATE

CLIENT_ADD, CLIENT_DELETE

CHECKLIST_UPDATE

NFRA_CIRCULAR_ADD

CATALOGUE_SYNC

CATALOGUE_MIGRATION

JSON_IMPORT

REPORT_GENERATE

REPORT_EMAIL, REPORT_EMAIL_FAILED

SMTP_SETTINGS_SAVE

🔁 Running Again / Maintenance
Every subsequent run
bash
cd C:\Users\<YourName>\nfra_dashboard     # or ~/nfra_dashboard
venv\Scripts\activate                     # Windows
# source venv/bin/activate                # macOS / Linux
streamlit run nfra_dashboard_v2.py
Data persists — no re-initialization occurs once nfra_audit.db exists.

Stopping the app
Press Ctrl + C in the terminal.

Updating the code
Replace nfra_dashboard_v2.py with a new version and restart. The DB schema is designed to be backward-compatible — the app runs automatic migrations on startup:

Adds missing columns to checklist (e.g., effective_from, source_circular, is_new)

Creates new tables (nfra_circulars, checklist_catalogue, settings) if missing

Runs CATALOGUE_MIGRATION to ensure existing clients have all catalogue items

⚠️ Before upgrading, always back up nfra_audit.db.

Freezing dependencies
bash
pip freeze > requirements.txt
Later, reinstall on any machine with:

bash
pip install -r requirements.txt
🧯 Troubleshooting
Symptom	Cause	Fix
SyntaxError: invalid decimal literal on line 1	File starts with Python interpreter banner	Delete the first line (Python 3.14.8 ...) — it's not code
TypeError: unsupported operand type(s) for +: 'method' and 'str'	pandas column named item collides with Series.item()	Fixed in v1.2 — all column access uses r["item"]
'streamlit' is not recognized	Venv not activated or package missing	Activate venv, then pip install streamlit
'python' is not recognized (Windows)	Python not on PATH	Reinstall Python, tick "Add Python to PATH"
ModuleNotFoundError: No module named 'streamlit'	Wrong interpreter	Verify (venv) in prompt
Port 8501 is already in use	Another Streamlit running	streamlit run nfra_dashboard_v2.py --server.port 8502
Login screen but no admin password printed	DB already existed	Delete nfra_audit.db and restart, OR reset via admin account
Charts show "image unavailable" in reports	kaleido missing/failing	pip install kaleido==0.2.1
ModuleNotFoundError: No module named 'docx'	Wrong package installed	pip install python-docx (not docx)
Report generation very slow	First-time chart rendering	Normal — 10–20 s first run, faster after
Blank white page in browser	Cache issue	Hard-refresh (Ctrl+F5 / Cmd+Shift+R)
SMTP error: ... when sending	Wrong credentials, blocked port, or Gmail without App Password	Verify in ⚙️ Settings → Test SMTP; use App Password for Gmail
Email sent but not received	Spam filter / wrong recipient	Check spam folder, verify recipient address
Import failed: ...	Malformed JSON	Verify the file has a "catalogue" array (see Export example)
Newly imported item not showing in old clients	apply_now not checked during import	Re-run import with "Also apply imported items to all existing clients" ticked, OR use 🚀 Sync Now
Unicode / encoding error in terminal	Non-ASCII characters	Already handled in code; ensure Python 3.10+
If none of these help, collect:

Python version (python --version)

Package versions (pip list)

Full error traceback from terminal

The action that triggered the error

🌐 Deployment Options
Local (default — recommended for a single machine)
bash
streamlit run nfra_dashboard_v2.py
Access at http://localhost:8501.

LAN (share with colleagues on same network)
bash
streamlit run nfra_dashboard_v2.py --server.address 0.0.0.0 --server.port 8501
Colleagues access via http://<your-IP>:8501.

⚠️ No HTTPS by default. Only do this on a trusted internal network.

Production-quality deployment
For firm-wide use, deploy behind:

Nginx with TLS (Let's Encrypt certificate)

Streamlit Community Cloud (free public URL, requires GitHub repo)

Streamlit in Snowflake (if you already have Snowflake)

Docker (write a Dockerfile based on python:3.11-slim)

The current app is not designed for direct internet exposure — it lacks HTTPS, session-level CSRF protections, and rate limiting.

🔒 Security Notes
What this app does well:

✅ Salted SHA-256 password hashing

✅ Cryptographically strong random initial passwords (secrets module)

✅ Forced first-login password change

✅ Full audit trail of actions

✅ Role-based access control

✅ No plaintext passwords in DB

✅ Parameterized SQL queries

✅ SMTP credentials restricted to Admin

✅ Email attachments use correct MIME types

What this app does NOT do (out of scope):

❌ HTTPS / TLS — must be added via reverse proxy

❌ Multi-factor authentication

❌ Password expiry / rotation policies

❌ Session timeout / auto-logout

❌ Rate limiting on login attempts

❌ Encryption of the SQLite file at rest

❌ Encryption of SMTP credentials in the settings table (stored plaintext in DB)

❌ Server-side secure deployment hardening

For production use, you MUST:

Deploy behind HTTPS (Nginx + certbot or Streamlit Cloud)

Enable firewall rules to restrict access to known IPs

Back up nfra_audit.db daily to a secure location

Review the audit log regularly

Enforce strong password policy at the org level

Protect .env and nfra_audit.db from unauthorized file access

Conduct a security review before exposing to any network beyond localhost

❓ FAQ
Q: Can multiple users be logged in simultaneously?
A: Yes. Streamlit supports multiple browser sessions. However, SQLite is file-based — under heavy concurrent writes you may see occasional "database is locked" errors. For a small audit team this is fine; for large usage, migrate to PostgreSQL.

Q: How do I add new NFRA checklist items?
A: Two ways:

Without touching code: Export catalogue as JSON, add items, re-import (recommended).

In code: Add to NFRA_2026_ITEMS or BASE_CHECKLIST_ITEMS in the source file, then restart.

Q: How do I sync catalogue items to existing clients?
A: Sidebar → 📡 NFRA Updates → 🚀 Sync Now. This adds every missing catalogue item to every client without overwriting existing status/remarks.

Q: Can I brand the app with our firm's logo?
A: Yes — modify the CSS h1 gradient and replace text in the sidebar/login with your firm name and logo image (st.image()).

Q: Does this work offline?
A: Yes! After the one-time pip install, the app runs entirely offline — no external API calls.

Q: Is the data encrypted at rest?
A: No. SQLite stores plaintext data. Passwords are hashed, but client names, remarks, SMTP credentials, and audit logs are stored in the clear. For encryption-at-rest, use full-disk encryption or migrate to an encrypted database.

Q: What if I accidentally delete nfra_audit.db?
A: You lose all users, clients, checklists, circulars, catalogue, audit logs, and SMTP settings. Restore from backup if available; otherwise reinitialize (fresh admin password will be generated).

Q: Why does the report render charts as PNG instead of interactive?
A: Word and PDF don't support interactive charts. PNG is the correct working-paper format for evidentiary use. HTML reports also use PNG to make the file fully self-contained (Base64 embedded), so it can be emailed as a single attachment with no external dependency.

Q: Where is my downloaded report saved?
A: Streamlit's download button uses your browser's default download folder. Check C:\Users\<You>\Downloads (Windows) or ~/Downloads (macOS/Linux).

Q: How do I change a user's role?
A: Log in as Admin → 👥 Users & Audit Log → 🔧 Update User Rights / Role / Status.

Q: What happens if I change my own role?
A: The change takes effect on your next login. Your current session retains the old role.

Q: Where are SMTP credentials stored?
A: In the settings table in nfra_audit.db, plaintext. For production, either use .env variables (still plaintext on disk but easier to protect) or encrypt the DB at rest with full-disk encryption.

Q: Can I email reports to multiple recipients?
A: Yes — comma-separate addresses in the To and Cc fields.

Q: What happens if SMTP is not configured?
A: The email panel shows a warning. You can still download the report and email it manually via your own email client.

Q: Can I add a future circular without restarting the app?
A: Yes — use 📡 NFRA Updates → 📥 Import Checklist Items (JSON) with the new items. They're added to the catalogue immediately and (if apply_now is ticked) pushed to all existing clients. No restart needed.

⚠️ Disclaimer
Important — please read carefully before use.

1. Nature of the software
This software (nfra_dashboard_v2.py, together with all accompanying files, documentation, and dependencies — collectively "the Software") is provided "AS IS" and "AS AVAILABLE", without warranty of any kind, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose, accuracy, completeness, or non-infringement.

2. No professional advice
The Software is a tool to assist auditors in organizing their quality review documentation. It does not constitute or replace:

Professional audit judgment

Legal, tax, or regulatory advice

A formal NFRA compliance certification

Any statutory or regulatory filing

The presence of NFRA reference codes in the checklist is indicative only. Users are responsible for ensuring their checklist items, review procedures, and audit documentation align with the current, applicable version of NFRA regulations, Standards on Auditing (SAs), the Companies Act 2013, and any other governing rules.

3. Accuracy of content
The checklist items and NFRA references included are illustrative and based on publicly available information at the time of writing. They may become outdated as NFRA issues new circulars, standards, or guidance. It is the user's sole responsibility to:

Verify all regulatory references

Update the checklist when regulations change

Confirm that the tool's output is suitable for the intended use

4. Data integrity and backups
The Software stores all data in a local SQLite file (nfra_audit.db). No automatic backup is performed. The authors take no responsibility for:

Data loss due to disk failure, accidental deletion, or corruption

Loss of access due to forgotten passwords

Any consequence of the database file being modified externally

Users MUST maintain their own backups before and during use, and should test the restore process periodically.

5. Security limitations
The Software is designed for internal, single-firm, trusted-network use. It is not hardened for internet exposure and includes no built-in HTTPS, MFA, rate limiting, session timeout, or enterprise-grade security controls. Any deployment beyond a trusted local network must be preceded by:

Independent security review

Deployment behind TLS-terminating reverse proxy

Network access controls

Explicit sign-off from the firm's IT / information security function

The authors disclaim all liability for security breaches, data leaks, or unauthorized access arising from deployment choices outside these recommendations.

6. Email and SMTP
The auto-email feature uses your firm's SMTP credentials. The authors take no responsibility for:

Emails that fail to deliver due to network, firewall, or SMTP provider policies

Content of emails sent through the app

Recipients receiving emails they should not have received (e.g., via mistyped addresses)

SMTP credentials being compromised (stored plaintext in settings table)

Users are responsible for verifying recipients before sending and for protecting SMTP credentials.

7. JSON import/export
The JSON import/export feature allows arbitrary data ingestion. The authors take no responsibility for:

Malformed or malicious JSON files

Incorrect checklist items imported

Data overwrites that occurred despite the "skip existing" safeguard

Content of imported items not being verified against actual NFRA regulations

Users must verify all imported content against the official NFRA circular before relying on it.

8. Regulatory compliance
Use of this Software does not by itself demonstrate NFRA compliance. It is a documentation aid only. The firm using this tool remains fully responsible for:

The quality of its audit work

The accuracy of the information entered

The adequacy of its quality control systems

Compliance with the Chartered Accountants Act 1949, NFRA Rules 2018, Companies Act 2013, and all applicable standards

9. Third-party components
This Software depends on third-party libraries (streamlit, pandas, plotly, python-docx, reportlab, kaleido, python-dotenv), each governed by its own license. The authors make no representation about those libraries' suitability, security, or licensing for the user's specific context.

10. Limitation of liability
To the maximum extent permitted by applicable law, the authors and contributors shall NOT be liable for any direct, indirect, incidental, special, consequential, or punitive damages, including but not limited to loss of data, loss of profit, loss of professional reputation, regulatory penalties, litigation costs, or business interruption, arising out of or in connection with the use, misuse, inability to use, or reliance on the Software — even if advised of the possibility of such damages.

11. No legal relationship
Provision and use of this Software does not create any attorney-client, accountant-client, advisor-advisee, or fiduciary relationship between the author and the user.

12. User responsibility
By installing, running, or otherwise using this Software, the user acknowledges that they have read, understood, and agree to this disclaimer, and accept full responsibility for all consequences arising from its use.

If you do not agree, do not install or use the Software.

📋 Version History
Version	Date	Notes
1.0.0	Initial release	Dashboard, RBAC, checklist, NFRA updates, audit trail, Word/PDF/HTML reports with embedded charts
1.1.0	NFRA 2025-26 update	13 new circular items, catalogue table, one-click sync, source circular + effective date columns, 5th report chart
1.2.0	Current	Auto-sync on new client, auto-email delivery via SMTP, JSON import/export, Settings page, pandas item collision fix