# Sticky Tasks

Pastel sticky notes for the Windows desktop, with tick-to-strike task lists that sync
to Google Tasks. Works offline. Windows 10 and 11.

## 1. Run it (as a Python script)

Save `sticky_tasks.py` anywhere, open it in IDLE and press F5, or in cmd:

    python sticky_tasks.py

The first run installs the libraries once (internet needed). A "My Tasks" note appears
and a tray icon (near the clock). Everything works offline from the start.

## 2. Google setup (once, by the person who administers the Google account)

You need a Google Cloud project that lets the app talk to Google Tasks.

1. Go to https://console.cloud.google.com and sign in with the Google Workspace admin
   account. Create a project, for example "Sticky Tasks".
2. Open **APIs & Services > Library**, search **Google Tasks API**, click **Enable**.
3. Open **APIs & Services > OAuth consent screen** (also called "Google Auth Platform").
   - User type / Audience: **Internal** (only available with Google Workspace; people
     inside your organisation sign in without any "unverified app" warning).
   - App name: Sticky Tasks. Add your support email.
   - Scopes / Data access: add `https://www.googleapis.com/auth/tasks`.
4. Open **Credentials** (or "Clients") > **Create credentials > OAuth client ID**.
   Application type: **Desktop app**. Name it "Sticky Tasks desktop". Click **Download JSON**.
5. Rename the file to `credentials.json`.

Using a normal Gmail account instead of Workspace: choose **External**, keep the app in
"Testing" and add each person as a **Test user**. In Testing mode Google signs you out
about every 7 days. Publishing the app (unverified) removes that limit but shows a
warning screen at sign-in.

### Signing in

Tray icon, right-click > **Sign in to Google**. The first time, the app asks you to pick
`credentials.json` (it copies it to `%APPDATA%\StickyTasks`). Your browser opens, you
approve, and sync starts. To set up other PCs, give them the same `credentials.json`;
each person signs in with their own account and sees only their own tasks.

The sign-in token is stored in Windows Credential Manager, not in a file.

## 3. How sync works

- Each note is one Google Tasks list. Each task is a Google task.
- Synced: title, description, due date, done / not done, list.
- App only (the Google Tasks API cannot store them): due time, all-day flag, repeat rule,
  note colour, note position and size.
- Repeat: when you tick a repeating task, the app creates the next one (with the next due
  date) and syncs it as a normal task.
- Reminders: the app shows a Windows notification at the due time while it is running.
  All-day tasks remind at 09:00 on the due date.
- Sync runs at start, every 5 minutes, a few seconds after each change, and on
  "Sync now". Offline changes are sent when the internet returns.
- Conflicts: the most recent edit wins. Existing Google lists appear as notes on the
  first sync. A note with the same name as an existing list links to it.
- Tasks created in Google's own app show here with the date only (their time and repeat
  rule are not visible to other apps).
- Deleting a note also deletes its Google Tasks list (you are asked first). Google may
  refuse to delete its default list; the note is removed locally in that case.

## 4. Using it

- Click the list name (with the small arrow) to pick another Google Tasks list. The window then shows that list's tasks. If that list was open in another window, the two windows swap lists.
- The up/down chevron at the left of the header collapses the note to its header only, and expands it again. The state is remembered.
- A round number badge in the header shows how many tasks were added or changed from Google Tasks (for example from your phone). Those tasks also carry a NEW tag. Click the badge, or open a task, to mark it as seen. The list dropdown shows which lists have new items.
- Tasks show the title with the due date underneath. The description is still stored and synced, and you can see or edit it in the task dialog.
- New list: list dropdown > "+ New list" (or the ... menu).

- Drag the header to move a note. Drag any edge or corner to resize.
- Coloured dot: change the colour (Lavender, Mint, Peach, Sky, Rose, Lemon).
- `...` new list / rename / sync / clear completed / mark all seen / delete, `x` hide (use the tray to show).
- Click a task to edit it. Right-click for Move up, Move down, Delete.
- Tray > **Keep notes**: Normal windows, Always on top, or On the desktop (below other windows).
- Tray > **Start with Windows**.

## 5. Build the .exe (paste in cmd, in the folder that holds sticky_tasks.py)

    python -m pip install --upgrade pyinstaller PyQt5 google-api-python-client google-auth-oauthlib keyring
    python -m PyInstaller --noconfirm --clean --onefile --windowed --name "Sticky Tasks" --collect-data googleapiclient --hidden-import keyring.backends.Windows sticky_tasks.py

The program is created at `dist\Sticky Tasks.exe`. The .exe skips the library install step.
Tip: in File Explorer open the folder, type `cmd` in the address bar and press Enter.

## 6. Test checklist

- [ ] App starts, tray icon appears, "My Tasks" note shows
- [ ] Add a task with title and description; tick it (strike-through, progress bar moves); untick
- [ ] Add a task with date, time and each repeat option; Custom repeat works (every 2 weeks, ends after 3)
- [ ] Tick a repeating task: the next occurrence appears
- [ ] Overdue task shows in red
- [ ] Reminder notification appears at the due time (set it 2 minutes ahead)
- [ ] Resize from every edge and corner; move; close and reopen the app: size and position are kept
- [ ] Change colours; restart: colours are kept
- [ ] Create a second note; move a task to it from the task dialog (List field)
- [ ] Sign in to Google; open Google Tasks in the browser: lists and tasks match
- [ ] Edit in Google Tasks, wait for sync (or Sync now): the change appears in the app
- [ ] Turn off Wi-Fi, edit tasks, turn it on: changes sync; status shows "Offline - will sync later" meanwhile
- [ ] Delete a task, a note; check Google Tasks
- [ ] Sign out and sign in again
- [ ] Start with Windows on, restart the PC
- [ ] Run the built .exe on a PC that has no Python
