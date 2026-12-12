# Sticky Tasks

A Windows desktop sticky-notes app that stays visible on the screen and syncs two-way with Google Tasks.

**Author:** Vinay  |  **Project:** AICA Level 2

## What it does
- Colourful notes on the desktop; each note is one Google Tasks list
- Tick a task and it strikes through, with a progress bar and counter
- Task dialog like Google Tasks: title, description, due date, time, all-day, repeat (daily, weekly, monthly, yearly, custom) and list
- List dropdown to switch lists, collapse/expand a note, resize from any edge, 6 colour themes
- Works offline (SQLite) and syncs when the internet returns
- Notification badge and NEW tag for tasks added or changed on other devices
- Windows reminders at the due time, system tray icon, start with Windows

## Why it is useful for a CA firm team
- Always visible on the desktop, so deadlines (GST, TDS, audit, ITR) are not out of sight
- Linked to Google Tasks, so due-date reminders reach the phone and other signed-in devices
- Tasks added elsewhere appear on the desktop after sync, with no extra communication
- Each member's tasks stay private in their own Google account

## Tech stack
Python 3, PyQt5 (interface), SQLite (offline storage), Google Tasks API with OAuth 2.0, keyring (Windows Credential Manager), PyInstaller (single .exe).

## Run it
    pip install -r requirements.txt
    python sticky_tasks.py

Google sign-in needs your own `credentials.json` (OAuth Desktop client). See [SETUP.md](SETUP.md). The credentials file is not included in this repository.

## Known limits
- Google Tasks stores only title, description, due date, done state and list. Due time and repeat rules are kept in the app only.
- Windows only (10/11).

## Screenshots
![Note](screenshots/note-expanded.png)
![Collapsed](screenshots/note-collapsed.png)
![List dropdown](screenshots/list-dropdown.png)
