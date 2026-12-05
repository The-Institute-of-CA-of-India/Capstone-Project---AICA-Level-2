# WorkPulse 2.1 — System Activity & Productivity Intelligence ⚡

WorkPulse is a Windows desktop app that tracks which application you actively use, for how long, and how your day
splits between productive, neutral and entertainment time. It shows the results in a Gen Z–style dashboard and
produces Word, PDF, Excel and CSV reports. It is transparent and privacy-first. You consent before anything is
recorded, a live indicator is always on screen, and nothing leaves your PC unless you turn on server sync.

## Highlights

| Area | What you get |
|---|---|
| 📡 Live tracking | Tracks the foreground window only. An app open in the background gets 0 seconds. Idle, lock, sleep and midnight are detected. Sessions are recovered after a crash. |
| 📱 App analytics | Total time, sessions, average and longest session, launches, last active and share for every app, plus window-title activity |
| 🌐 Websites & ChatGPT | Domain time and visits from browser window metadata, or from the optional companion extension for exact domains |
| 👁️ Blinking-eye reminders | Fires every 5/10/15/20/30 minutes of continuous use. You can show an animated eye, a toast and/or a mini floating window. Reminders reset when you switch apps, never fire while you are idle, and never stack. |
| 🌿 Touch-grass breaks | Prompts a 20-20-20 eye break after long continuous screen time |
| 🎯 Focus sessions | Pomodoro timer (15/25/50/90 min or custom). Entertainment apps count as interruptions, and app reminders are muted during a session. |
| 📈 Productivity | Productive / Neutral / Entertainment plus your own custom categories. Shows a configurable 0–100 score with an explanation of how it was calculated. |
| 🏅 Goals & badges | Daily goals, per-app limits, XP and levels, 🔥 streaks and 16 achievements |
| 🎁 Pulse Wrapped | A story-style recap of your day, week or month that you can save as an image. Includes a mood vibe-check. |
| 🪪 Me page | Your profile (nickname, role, status, photo) plus details read from Windows: user, full name, PC, OS and build, CPU, RAM, disk, battery, uptime and IP. These stay local. |
| 📄 Reports | Daily, weekly and monthly reports with 12 sections, charts, headers and footers, page numbers, and comparisons and trends |
| 🕰️ History | Today vs yesterday, this week vs last week, a 30-day trend and the top app per month |
| 🚨 Alerts | Long sessions, excessive idle time, daily limits, goals reached, late-night use and unusually high usage |
| ☁️ Server (optional) | FastAPI with SQLite or PostgreSQL, a device registration code, HTTPS and an admin dashboard showing sync status. Only summaries are synced. |
| 💾 Data | Automatic daily backups, restore, retention period, raw export and delete-by-range |
| 🔐 Accounts & sign-in | Several users on one PC, each with their own private data. Admin and user roles, PBKDF2-hashed passwords, a 5-minute lockout after 5 failed attempts, switching user, and a full sign-in history. |
| 📸 Photo check-in | Optional and transparent. Takes one photo at sign-in and/or Windows unlock, with a live preview and a 3-second countdown. Photos are stored locally, visible to admins, and deleted automatically after N days. Never hidden or continuous. |
| 📊 Excel activity log | A workbook per user per month, updated automatically every 15 min and on exit. Sheets: daily summary, sessions, websites, idle and away (with reasons), reminders and alerts, focus, sign-ins. Admins can export one workbook covering all users. |
| 🗂️ Projects & timesheets | Rules map window titles, apps or sites to projects and clients, including past data. Hours by project, a weekly Excel timesheet, and meetings read from Outlook. |
| 👋 Where were you? | After time away, one click tags it as a meeting, break, offline work, phone call or personal time |
| 🎧 Meeting awareness | While the microphone is in use (Teams, Zoom), listening without typing counts as active, not idle |
| ⌨️ Global hotkey | Ctrl+Alt+P pauses or resumes from any app |
| 🧠 Smart categories | Apps WorkPulse has never seen are categorised automatically from their names |
| 🛡️ Focus guard | The browser extension warns when you open an entertainment site during a focus session |
| ✍️ Auto summary | A plain-language weekly summary on History and in weekly/monthly reports |
| 🎨 Themes | Neon Night, Sunset Drip, Pastel Cloud and Corporate Navy |
| 🌿 Wellbeing | Private mood and step check-ins, water/break/stretch logs, a simple daily wellness score, and timed 1–3 minute guided movement, eye and mindfulness breaks. General wellbeing ideas, not medical advice. |
| ✉️ Email reports | Optional daily or weekly PDF delivery over SSL SMTP to addresses you choose. SMTP credentials are stored with Windows Credential Manager through keyring. |

## Quick start (Windows 10/11)

1. Install **Python 3.10+** from python.org and tick **"Add python.exe to PATH"**.
2. Double-click **`WorkPulse_Setup.bat`**. It checks Python, creates `.venv`, installs any packages that are
   missing (it skips this on later runs), creates the folders and initialises the database.
3. Choose **[1] Launch** (later, just double-click **`Start_WorkPulse.bat`**). On first start you create the
   **admin account**. The admin can add more users in **Users & Security**.
4. Use **`Build_EXE.bat`** to create `dist\WorkPulse\WorkPulse.exe`. To make a proper Windows installer, open
   **`WorkPulse_Installer.iss`** in Inno Setup and press Compile.

To build the EXE by itself, run **`Build_EXE.bat`**. Copy the whole `dist\WorkPulse` folder to any PC. Python is not
needed on that PC.

```
WorkPulse/              <- dist\WorkPulse after building
  WorkPulse.exe
  config/  database/  reports/  logs/  backups/
  extension/            <- optional browser companion
```

## Project structure

```
main.py                     entry point (--minimized, --init-db, --version)
workpulse/
  config.py                 paths, bootstrap config
  logger.py                 rotating logs
  database.py               SQLite schema, migrations, transactions, backup/restore
  settings.py               typed settings store
  win_api.py                foreground window / idle / lock detection (ctypes)
  classifier.py             app & site categories, privacy-safe title handling
  tracker.py                background tracking engine (sessions + segments)
  analytics.py              all metrics, computed from stored data
  focus.py                  focus sessions
  gamification.py           XP, levels, streaks, achievements, vibe, Wrapped
  alerts.py                 automated alerts
  reports.py                DOCX / PDF / XLSX / CSV reports + charts
  sync.py                   opt-in server sync client
  browser_bridge.py         localhost receiver for the browser extension
  system_info.py            person & device details (local only)
  data_manager.py           backups, retention, export, delete, autostart
  app_context.py            wires services together
  ui/                       PySide6 UI: theme, widgets, charts, popups, main window, pages/
server/                     FastAPI central server + dashboard.html
extension/                  Chrome/Edge MV3 companion extension
tests/                      pytest suite (tracker, privacy, reports, sync, bridge, backups)
tools/                      icon builder, dependency check, sample reports, UI smoke test
docs/                       ARCHITECTURE.md, USER_MANUAL.md, TROUBLESHOOTING.md
samples/                    sample reports generated from scripted test data
```

## Privacy at a glance

WorkPulse never records keystrokes, the clipboard, screenshots, passwords, document contents, chat prompts or full
URLs. Window titles are optional. Titles from AI chats, email, messaging, sign-in and banking pages are replaced with
just the site name. Email addresses are masked, and incognito/private windows are not recorded in detail.

See [docs/USER_MANUAL.md](docs/USER_MANUAL.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
