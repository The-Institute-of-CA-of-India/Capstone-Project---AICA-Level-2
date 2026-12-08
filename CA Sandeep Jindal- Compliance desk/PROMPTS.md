# Compliance Desk – Ready-to-paste prompts for Claude Code

How to use: open the `compliance-desk` folder in VS Code, open Claude Code, and paste ONE
prompt at a time. Finish testing each phase and commit it with Git before pasting the next.
Each prompt asks Claude to plan first – read the plan, then reply "go".

---

## Phase 0 – Set up the project

```
Read CLAUDE.md fully. Then set up the project on this Windows PC:
1. Create the folder structure from CLAUDE.md section 3 (empty files are fine for now).
2. Create a Python virtual environment in "venv" and install: flask, waitress, apscheduler,
   openpyxl, python-docx, cryptography, python-dotenv, pytest, pyinstaller.
   Save them to requirements.txt.
3. Create .gitignore exactly as described in CLAUDE.md, and a .env.example with dummy values.
4. Initialise Git and make the first commit "Project setup".
Explain each step in simple words as you go. Tell me how to activate the venv myself.
```

## Phase 1 – Skeleton, database and layout

```
Phase 1. Using CLAUDE.md:
- Create app/__init__.py with create_app(), app/db.py and app/schema.sql with all tables
  from section 6, created automatically on first run.
- Create the base layout template with the indigo sidebar, fonts and colours from section 4,
  matching mockups/dashboard.png (menu items only, pages can be placeholders).
- Create run.py that starts the app with Waitress on 0.0.0.0:5000, plus a "dev" option that
  uses Flask's debug server.
Plan first and wait for my "go". After building, tell me how to run it and what I should see.
```

## Phase 2 – First-time setup wizard

```
Phase 2. Build the 6-step setup wizard from CLAUDE.md section 8 item 2, matching
mockups/setup-wizard.png. It must appear only when the firm is not yet set up.
- Step 2: any number of partners/admins with access level (Admin / Manager / Partner view only);
  at least one must be Admin.
- Step 3: any number of staff with "x staff added" counter and add-row button; Excel import of staff.
- Step 4: module toggles saved to the modules table, plus "Add custom box".
- Step 5: Gmail address + app password saved to .env (not the database), "Send test email"
  button, backup folder and time, reminder-day chips.
- Each admin and staff member gets a temporary password shown once on the Finish step.
Plan first, then build. Tell me how to test the whole wizard.
```

## Phase 3 – Login and roles

```
Phase 3. Add login/logout and roles from CLAUDE.md section 5: hashed passwords, forced
password change on first login, 8-hour session timeout, role-based access decorators,
admin screen to add/disable users, and the audit_log for every data change.
Plan first, then build. Give me a test checklist: log in as admin, manager, view-only partner
and staff, and show what each should and should not see.
```

## Phase 4 – Clients and bulk import

```
Phase 4. Build the Clients screen and Bulk import from CLAUDE.md section 8 items 5 and 6.
- Client add/edit with PAN and GSTIN validation and a checklist of applicable compliances.
- Bulk import from .xlsx and from .docx (tables), with a downloadable Excel template,
  column mapping, preview with errors flagged (bad PAN/GSTIN, duplicates, missing email),
  and import only after I confirm.
- Also create tools/make_dummy_clients.py that writes an Excel file of 25 fictional clients
  for testing (no real names, PANs or GSTINs).
Plan first, then build. Tell me how to test with the dummy file.
```

## Phase 5 – Due-date engine and tasks

```
Phase 5. Build app/duedates.py from CLAUDE.md section 7:
- Seed the default rules table (all marked needs_verification).
- Generate tasks for each client's applicable rules for the selected financial year.
- Admin screen to enter a revised date for a rule and period; all open tasks update and show
  original and revised dates.
- pytest tests for monthly, quarterly, yearly rules, the March TDS case and overrides.
Plan first, then build. Run the tests and show me the results in simple words.
```

## Phase 6 – Dashboard, calendar and tasks

```
Phase 6. Build the Dashboard, Calendar and Tasks screens from CLAUDE.md section 8 items 4, 7
and 8, matching mockups/dashboard.png exactly: coloured module boxes with real counts,
"+ Add a box", status strip, "Due in the next 7 days" table with original/revised dates,
month calendar with coloured marks, staff workload bars. Tasks screen: filters by module,
staff, status and month; status updates; remarks. Staff see only their own tasks.
Plan first, then build. Tell me how to check the counts are correct.
```

## Phase 6b – Notices and Reports

(Added during the build: CLAUDE.md section 8 items 10 and 11 were not covered by any phase.)

```
Phase 6b. Build the Notices register and Reports from CLAUDE.md section 8 items 10 and 11:
- Notices: GST and Income-tax notices with reference no., section (free text), date received,
  reply due and hearing dates, status (Open / Reply filed / Closed). Each notice has one linked
  task that follows the next date (reply, then hearing), so it shows on the dashboard.
  Admin/Manager add and edit; staff see their own clients' notices and work through the task.
- Reports (Admin, Manager, Partner): summaries by box and by staff (open, overdue, filed on time,
  late) and Excel downloads of tasks, the notices register and the client list.
Plan first, then build. Tell me how to test it.
```

## Phase 7 – Email to client

```
Phase 7. Build the Email to client screen from CLAUDE.md section 8 item 9, matching
mockups/email-to-client.png:
- Seed email_templates for all 7 topics with their document checklists and 3 tones.
- Live draft preview that updates as I tick items, change tone or reply-by date.
- Send via Gmail SMTP (section 9), "Save as Gmail draft" (use IMAP APPEND to the Drafts
  folder), "Share on WhatsApp" (wa.me link), "Copy text". Log every sent email.
- Admin can edit templates and checklists in Settings.
Plan first, then build. Test by sending an email to my own address only.
```

## Phase 8 – Reminders, special tasks and WhatsApp alerts

```
Phase 8. Using APScheduler:
- Every morning at 9:00, email each staff member a list of their tasks due on the reminder
  days chosen in settings, plus anything overdue. One email per person, not per task.
- Special tasks: "+ Assign" form for admins/managers (title, client optional, staff, due date,
  notes). After saving, open a WhatsApp click-to-send link to the staff member with the task
  details, and show "WhatsApp opened" on the Special tasks panel.
- Add a "Send reminders now" button for testing.
Plan first, then build. Tell me how to test without waiting until 9 AM.
```

## Phase 9 – Email-to-task and Google Drive backup

```
Phase 9. Build from CLAUDE.md section 9:
- Email-to-task via IMAP polling every 5 minutes, only from admin/manager email addresses,
  subject format "TASK @Name Title – Client – Date". Reply to the sender with a confirmation
  or a clear error if something could not be understood.
- Daily database backup to the Google Drive for desktop folder using SQLite's backup API,
  keeping the last 30 copies, plus a "Back up now" button and a "Restore from backup" option
  for admins (with a confirmation step).
Plan first, then build. Give me a test checklist.
```

## Phase 10 – Licensing

```
Phase 10. Build the licensing system from CLAUDE.md section 10.
1. Create license_generator.py and tell me to MOVE it to a folder outside this project
   (e.g. Documents\CD-Licensing). It must never be committed. It creates the Ed25519 key pair
   on first run and generates licence.key from: Machine ID, firm name, expiry date, max users.
2. In the app: app/licensing.py with the embedded PUBLIC key, Machine ID calculation,
   verification on startup and daily, the Activation screen (shows Machine ID with Copy
   button, upload licence.key), expiry banner 15 days before, and user-count limit.
3. Make sure no page works without a valid licence, but data is never deleted.
Plan first, then build. Then walk me through: generate a licence for this PC, activate it,
test an expired licence, and test a licence made for a different Machine ID.
```

## Phase 11 – Run on the office LAN and package as .exe

```
Phase 11.
1. Show me how to give the server PC a fixed IP address, open port 5000 in Windows Firewall
   for Private networks only, and open the app from another computer on the LAN.
2. Package the app with PyInstaller (one-folder build) so it starts by double-clicking
   "Compliance Desk.exe", opens the browser automatically, and keeps data/ and .env next to
   the exe. Make sure license_generator.py and any private key are NOT included.
3. Show me how to make it start automatically when Windows starts.
Plan first, then build. Give me a final test checklist.
```

## Phase 12 – Final testing and documentation

```
Phase 12. Prepare for capstone submission:
1. Run all tests and do a full walk-through with the dummy data; list any bugs and fix them.
2. Write README.md: what the app does, features, tech used, setup steps, how licensing works,
   security notes, limitations and future scope (WhatsApp Business API for two-way messages,
   Tally import, mobile view).
3. Make a list of screenshots I should take for my report, in order.
Explain the overall architecture to me in simple words so I can answer evaluator questions.
```

---

## Handy prompts any time

**Something is broken**
```
I got this error when I [describe what you clicked]: [paste error]. Explain the cause in
simple words, then fix it.
```

**Help me understand the code (for the viva)**
```
Explain how [file or feature, e.g. duedates.py] works as if I am a CA, not a programmer.
Use one example with real numbers. Then ask me 3 questions an evaluator might ask.
```

**Before committing**
```
Review what changed in this phase. Check for bugs, secrets in code, and anything not matching
CLAUDE.md. Then suggest a Git commit message.
```
