# WorkPulse — Architecture, Database Design & UI Layout

## 1. System architecture

```
┌──────────────────────────── WorkPulse desktop (one process) ─────────────────────────────┐
│                                                                                           │
│  UI thread (PySide6)                       Background threads                             │
│  ┌───────────────────────────┐            ┌──────────────────────────────┐                │
│  │ MainWindow + 13 pages      │◄─snapshot──│ ActivityTracker (1 s poll)   │──► SQLite      │
│  │ Popups (eye / mini / pulse)│◄─events────│  win_api: foreground, idle,  │   (WAL mode)   │
│  │ Tray icon, toasts          │            │  lock │ classifier │ privacy │                │
│  │ QTimers: 1 s live,         │            └──────────────────────────────┘                │
│  │ 15 s refresh, 60 s alerts, │            ┌──────────────────────────────┐                │
│  │ 5 min maintenance          │──jobs─────►│ QThreadPool workers          │──► reports/    │
│  └───────────────────────────┘            │ (queries, reports, backups)  │                │
│                                            └──────────────────────────────┘                │
│                                            ┌───────────────┐  ┌───────────────────┐        │
│                                            │ SyncClient     │  │ BrowserBridge     │        │
│                                            │ (opt-in, HTTPS)│  │ 127.0.0.1 only    │        │
│                                            └───────┬───────┘  └─────────▲─────────┘        │
└────────────────────────────────────────────────────┼────────────────────┼──────────────────┘
                                                     │                    │ domain only
                                     daily summaries │                    │
                                                     ▼                    │
                         ┌───────────────────────────────┐     ┌──────────┴──────────┐
                         │ FastAPI server + PostgreSQL    │     │ Chrome/Edge MV3     │
                         │ device registration, admin UI  │     │ companion extension │
                         └───────────────────────────────┘     └─────────────────────┘
```

**Key design decisions**

* **Foreground-only accounting.** Each tick reads `GetForegroundWindow` → PID → executable. A background app gets
  no time. UWP apps hosted by `ApplicationFrameHost.exe` are resolved to their real process.
* **Sessions and segments.** A *session* is one continuous foreground stretch of an app. A *segment* is a part of a
  session with one window title or website. Segments always add up exactly to their session. Website and category
  analytics use segments, so YouTube in Chrome counts as Entertainment while GitHub in Chrome counts as Productive.
* **Idle, locked and paused time are stored separately** in `idle_periods`. When the user goes idle, the session is
  closed at the moment of the *last input* (now − idle seconds), not at detection time, so the idle threshold is
  never counted as usage.
* **Sleep and suspend.** If two ticks are more than max(30 s, 6 × poll) apart, the session is closed at the last tick.
* **Midnight.** Sessions and idle periods are split at local midnight, so every row belongs to exactly one day.
* **Crash recovery.** Open rows are heartbeated every 5 s. On startup, any row still open is closed at its last
  heartbeat (`end_reason='recovered'`).
* **Integrity.** A `floor` timestamp prevents overlapping rows. `CHECK (duration >= 0)` makes negative durations
  impossible, and sessions shorter than 1 s are discarded. The tests check for no overlaps, no negative durations,
  and that segments add up to their sessions.
* **UI never blocks.** The tracker runs on its own thread. Page queries, reports, backups and sync run on
  `QThreadPool` workers, and results come back to the UI thread through Qt signals.

## 2. Database design (SQLite, WAL)

| Table | Purpose | Key columns |
|---|---|---|
| `applications` | One row per executable | exe (unique), display_name, exe_path, category, excluded, first_seen, last_seen |
| `application_categories` | Productive/Neutral/Entertainment + custom | name (unique), kind ∈ {productive, neutral, entertainment}, color, builtin |
| `site_categories` | Per-domain overrides | domain (PK), category |
| `activity_sessions` | Foreground stretches | id, device_id, app_id, app_name, exe, pid, window_title, start_ts, end_ts, duration, category, **day**, is_open, end_reason |
| `activity_segments` | Title/site slices of sessions | session_id (FK, cascade), window_title, site, new_visit, start_ts, end_ts, duration, category, day |
| `idle_periods` | Idle / locked / paused | kind, start_ts, end_ts, duration, day, is_open |
| `reminder_logs` | Every reminder, break and alert | ts, day, kind, app_name, elapsed, modes, suppressed, acknowledged, ack_ts |
| `daily_summaries` | Rolled-up per day (history + sync) | day (PK), active, idle, productive, neutral, entertainment, sessions, switches, top_app, score, focus_minutes, apps_json, updated_ts, synced_ts |
| `user_settings` | JSON key/value settings | key, value |
| `focus_sessions` | Pomodoro sessions | label, start_ts, end_ts, planned, actual, status, interruptions, primary_app, day |
| `sync_logs` | Sync attempts | ts, status, message, records |
| `audit_logs` | Consent, pause, backups, deletes, category changes | ts, event, detail |
| `mood_logs` | Vibe check | ts, day, mood, note |
| `achievements` | Unlocked badges | code (PK), unlocked_ts |

There are indexes on `day`, `start_ts`, `(exe, day)` and `(site, day)`. Timestamps are epoch seconds. `day` is the
local `YYYY-MM-DD` used for fast range filtering.

## 3. UI layout

```
┌──────────────┬──────────────────────────────────────────────────────────────────────────┐
│ ⚡ WorkPulse  │  🏠 Overview                          ● LIVE   19:42:07   [⏸ PAUSE]      │
│              │  Your day at a glance                          Tue 24 Nov                 │
│ 🏠 Overview  ├──────────────────────────────────────────────────────────────────────────┤
│ 📡 Live      │ ╔══════════ gradient hero: greeting · screen time · rings · streak ═════╗ │
│ 📱 Apps      │ ╚═══════════════════════════════════════════════════════════════════════╝ │
│ 🌐 Websites  │ [● NOW VIBING IN  Microsoft Excel · Budget.xlsx      Productive  12:31 ] │
│ 📈 Product.  │ [🚀][🧩][🎮][😴][🏆]  stat cards                                         │
│ 🎯 Focus     │ [📂][🔀][⏱][🤿][🎯]                                                      │
│ 🏅 Goals     │ [ Top apps bar chart          ][ Time-split donut ]                      │
│ 🎁 Wrapped   │ [ Hourly stacked timeline                                       ]        │
│ 📄 Reports   │ [ Smart insights ✨                                              ]        │
│ 🕰 History   │                                                                          │
│ ☁️ Server    │                                                                          │
│ 🪪 Me        │                                                                          │
│ ⚙️ Settings  │                                                                          │
│ [avatar name]│                                                                          │
└──────────────┴──────────────────────────────────────────────────────────────────────────┘
```

Pages: Overview · Live Activity · App Analytics · Website Analytics · Productivity · Focus Sessions · Goals & Badges ·
Pulse Wrapped · Reports · History · Server Sync · Me · Settings. All charts are custom-painted with QPainter and
show hover tooltips.

## 4. Implementation plan (as delivered)

1. Core: config, logging, database/schema, settings.
2. Tracking: Windows API layer, classifier and privacy rules, tracker engine, plus tests for every edge case.
3. Analytics: summaries, app and site usage, hourly and daily series, score, insights, comparisons.
4. Features: reminders, breaks, focus, goals, gamification, alerts, system info, data management.
5. Reports: matplotlib charts, then DOCX, PDF, XLSX and CSV output.
6. Connectivity: sync client, FastAPI server and dashboard, browser bridge and extension.
7. UI: theme system, widgets, charts, popups, 13 pages, tray, consent.
8. Packaging: setup and build scripts, PyInstaller spec, icon, docs, sample reports.

## 5. Score formula

```
score = productive_ratio × Wp  +  min(1, focus_time / focus_goal) × Wf  +  max(0, 1 − 2 × idle_share) × Wi
        (each part normalised by Wp + Wf + Wi; defaults 50 / 30 / 20)
Productivity Ratio = productive usage ÷ total active usage × 100
```

The score describes how time was distributed across applications. It does **not** measure the quality or amount of
work produced.
