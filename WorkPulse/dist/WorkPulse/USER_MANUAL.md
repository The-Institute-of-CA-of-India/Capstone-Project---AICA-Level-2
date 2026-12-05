# WorkPulse User Manual

## Getting started
1. Start WorkPulse from `WorkPulse.exe`, or from `WorkPulse_Setup.bat` → **[1] Launch**.
2. Read the welcome screen, tick **I understand**, and click **Let's go 🚀**. Nothing is recorded until you do.
3. WorkPulse appears in the system tray (bottom-right). The coloured dot at the top of the window shows the state:
   **LIVE** (green), **IDLE/LOCKED** (grey) or **PAUSED** (amber).
4. Closing the window keeps WorkPulse running in the tray. To quit, right-click the tray icon → **Quit WorkPulse**.

**Pause instantly** with the big **⏸ PAUSE MONITORING** button, or from the tray menu. Paused time is never counted.

## Accounts and signing in (new in 2.1)
* **First start:** create the administrator account (username, display name, password with letters and numbers).
* **Every start:** sign in. Each user only sees their own activity; data lives in `database\users\<name>.db`.
  Tick *Sign me in automatically* only on a personal PC.
* **Security:** passwords are stored as salted PBKDF2 hashes. After 5 wrong passwords the account is locked for
  5 minutes. There must always be at least one active administrator.
* **Switch user:** Users & Security → *Switch user / sign out*, or use the tray menu.
* **Users & Security (admins):** add users, reset passwords, make someone admin, disable or delete accounts,
  require a photo check-in per user, set the photo policy, see the sign-in history of everyone, and export one
  Excel log for all users.

### Photo check-in (optional)
When it's switched on (per user, for everyone at sign-in, or at every Windows unlock), a window opens with a live
camera preview and a 3-second countdown, then takes **one** photo. The camera light is on and the window is visible
the whole time. WorkPulse never takes photos silently, in the background or continuously. Photos are saved in
`photos\<user>\` on this PC, appear in the sign-in history (select a row to preview), and are deleted after the
number of days you set (default 30). Skipping is allowed and is recorded in the history.

### Excel activity log
`logs\excel\WorkPulse_Log_<user>_<YYYY-MM>.xlsx` is rewritten every 15 minutes and on exit. It has filterable
sheets: Daily summary, Sessions (every app stretch with start, end, title, site and category), Websites, Idle &
away (with the reason you gave), Reminders & alerts, Focus, and Logins. Open it from Reports, from the tray, or from
Settings → Data. If the file is open in Excel, WorkPulse saves a time-stamped copy instead.

## Pages

**🏠 Overview.** Shows today's screen time, productivity ratio, score, streak and level. The *Now vibing in* card
shows the live app and a session timer. You also get stat cards for productive, neutral, entertainment and idle
time, the most-used app, openings, switches, average and longest session, and focus time. Below those are the top
apps, the time-split donut, the hourly timeline and smart insights. Hover over any chart to see exact values.

**📡 Live Activity.** Shows the current app, executable, PID, window and site, a session timer, your continuous
screen streak, time since last input, switches in the last hour, and a countdown to the next reminder. The last 40
sessions are listed with how each one ended (switch, idle, locked, paused, sleep, midnight or shutdown).

**📱 App Analytics.** Choose Today, Yesterday, 7 days, 30 days, This month or any single day. Click an app to:
* see window-title activity (for example, which workbooks you had open in Excel),
* change its **category**, optionally applying the change to past data as well,
* **rename** it, **exclude** it from tracking, or **set a daily limit**.

**🌐 Website Analytics.** Shows ChatGPT foreground time (browser and desktop app), visits and average visit, total
browser time and extension status, plus a ranking of domains. You can recategorise or exclude any domain. ChatGPT
time means a ChatGPT tab or app was the active window. It is not conversation time.

**📈 Productivity.** Shows the score and how it was calculated, today's split by type and a 14-day productivity
trend. From here you can manage categories (add custom ones with a type and colour) and adjust the score weights.

**🗂️ Projects & Timesheets.** Add rules such as *title contains "Acme" → project "Acme audit", client
"Acme Ltd"*. The first matching rule wins, and rules also apply to past days. The page shows hours by project and
client. **Export timesheet** creates an Excel file with hours per project per day, a Detail sheet, and (optionally)
your Outlook meetings, read-only through Outlook desktop.

**👋 Where were you?** After an idle stretch (5 minutes by default), a small pop-up asks what you were doing. Tag it
as a meeting, break, offline work, phone call or personal time. Reports and the Excel log show the tagged time.

**🎧 Meeting awareness.** While an app is using the microphone (a Teams or Zoom call), time without typing still
counts as active.

**⌨️ Ctrl+Alt+P** pauses or resumes monitoring from anywhere.

**🎯 Focus Sessions.** Pick 15, 25, 50 or 90 minutes or a custom length, add an optional label, then press
**Start**. Switching to an entertainment app or site counts as an interruption. App reminders are muted during focus
if that setting is on. When a session completes you get a notification and +25 XP.

**🏅 Goals & Badges.** Shows your level and XP, your 🔥 streak (days you hit the productive-minutes goal), daily goal
progress bars, app limits, and the achievement grid.

**🎁 Pulse Wrapped.** A story-style recap of today, yesterday, this week or this month. Use **📸 Save as image** to
share it, and log your mood with the vibe-check emojis.

**📄 Reports.** Choose a type (Daily, Weekly or Monthly), any day within the period, and the formats you want (Word,
PDF, Excel, CSV). The report opens automatically when it's ready. The *Recent reports* list opens files on
double-click. Daily reports contain these 12 sections:
1 Executive Summary · 2 Total Active Usage · 3 Application-wise Usage · 4 Average Session Duration · 5 Most Frequently
Used Application · 6 Longest Session · 7 Idle Time Analysis · 8 Switching Analysis · 9 Productivity Classification ·
10 Hourly Activity · 11 Reminder Statistics · 12 Observations & Recommendations.
Weekly and monthly reports add a *Comparative Analysis and Trends* section.

**🕰️ History.** Compares today with yesterday and this week with last week. Also shows a 30-day trend, a weekday
comparison, the top app per month and a daily log.

**☁️ Server Sync.** Optional. Enter the server URL (HTTPS), a device name and the registration code from your
administrator, then click **Register device** and tick **Enable**. The page lists exactly what is shared. **Sync now**
uploads immediately, and the sync log shows every attempt.

**🪪 Me.** Set your nickname, role, status and photo. The *This PC* section reads your Windows user, full name,
computer, domain, account type, OS and build, CPU, cores, RAM, disk, power, uptime, IP, locale and time zone. All of
this stays on your computer. Toggles let you hide it from this page or from reports.

**⚙️ Settings.** Changes save instantly.
* **General:** master monitoring switch, start with Windows, minimise to tray, floating Pulse widget,
  notifications, idle threshold, monitoring schedule, theme.
* **Reminders:** on/off, interval (5/10/15/20/30 min), modes (blinking eye, toast, mini window), mute during focus,
  auto-hide, monitored apps (leave empty for all apps), a test button, and touch-grass breaks.
* **Privacy:** store window titles, detect websites, excluded apps and sites, withdraw consent.
* **Alerts:** long-session, idle and late-night thresholds.
* **Data:** move the database, change the reports folder, retention period, automatic backups, back up now,
  restore, export raw records, delete a date range, delete everything.
* **Browser extension:** bridge on/off, port, pairing token.

## How reminders work
* The timer measures continuous use of **the same app**. It resets when you switch apps, go idle (no input for the
  idle threshold) or lock the screen.
* At each interval WorkPulse shows *"You have been using Microsoft Excel for 5 minutes."* using the modes you chose.
* If a reminder is already on screen, the new one is logged as *suppressed* and not shown, so reminders never stack.
* **Got it** marks it acknowledged. **Snooze** skips reminders for one interval.

## Browser extension (optional, more accurate websites)
1. Open `chrome://extensions` or `edge://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and select the `extension` folder.
3. Click the extension icon, paste the **port** and **pairing token** from Settings → Browser extension, then click
   **Save & test**.
The extension sends only the active tab's domain to `127.0.0.1`. It never sends full URLs or page content, and it
ignores incognito tabs.

## Running the central server (administrators)
```
pip install -r server/requirements.txt
set WORKPULSE_REGISTRATION_CODE=choose-a-long-code
set WORKPULSE_ADMIN_TOKEN=choose-another-long-token
set WORKPULSE_DATABASE_URL=postgresql+psycopg://user:pass@dbhost/workpulse   (optional; SQLite by default)
uvicorn server.app:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem
```
Open `https://server:8443/` and sign in with the admin token. The dashboard shows every device with its sync status:
**ok** (less than 24 h since last sync), **delayed** (24–72 h), **missing** (more than 72 h) or **never**. It also
shows usage by device and the top apps across devices. You can revoke a device with
`POST /api/v1/devices/{id}/revoke`.

## Data locations
WorkPulse keeps `config/`, `database/`, `reports/`, `logs/` and `backups/` next to `WorkPulse.exe`. If that folder
is read-only (for example under Program Files), it uses `%LOCALAPPDATA%\WorkPulse` instead. You can override the
location with the `WORKPULSE_HOME` environment variable.
