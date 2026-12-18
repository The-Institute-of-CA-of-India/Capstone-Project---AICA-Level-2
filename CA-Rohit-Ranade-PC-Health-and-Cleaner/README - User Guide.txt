PC HEALTH CHECK AND TEMP CLEANER  (version 2.0)
by CA Rohit Ranade
================================================

WHAT YOU NEED
  Only the file "PC Health and Cleaner.exe".
  Nothing else to install: no Python, no downloads. Everything is inside the .exe.
  Works on Windows 10 and Windows 11.

SETTING IT UP (one time)
  1. Copy "PC Health and Cleaner.exe" to your own PC, for example to
     your Desktop or Documents folder. (Do not run it from a shared/network drive
     if you want the daily 11 AM check.)
  2. Double-click it.
  3. The first time, Windows may show "Windows protected your PC". This is
     normal for small self-built software that is not code-signed. Click "More info", then "Run anyway".

WHAT YOU SEE
  The health check starts by itself when the app opens (10 to 30 seconds).
  It only READS information. It never changes or deletes anything.

  Front screen:
    - Overall PC health score out of 100: Healthy (green), Fair (amber),
      or Needs attention (red)
    - Counts of items To fix / To watch / Notes / OK
    - Cards for disk space, memory, processor, last restart, temp files,
      antivirus and Windows Update
    - "What the check found": every finding with a colour tag
        DO THIS (red)   WATCH (amber)   NOTE (blue)   OK (green)
      and what to do about it in plain language
    - "Recommended actions": nothing runs until you approve it

APPROVING ACTIONS
  Click "Review all, one by one". For each action you see what it will do,
  the risk, and the risk level (LOW / MEDIUM), then choose
  Approve, Skip or Stop reviewing.
    Empty the Recycle Bin  - MEDIUM: files can no longer be restored
    Restart the PC         - MEDIUM: save your work first; you get a
                             2-minute warning and can cancel
    Everything else        - LOW, or only opens a Windows screen for you

CLEANING TEMP FILES
  Open the "Clean temp files" tab.
    1. Tick what to clean (your temp folder and Windows temp are ticked).
    2. Click "1. Scan". Nothing is deleted at this step.
    3. Click "2. Delete" and confirm with "Yes".
  Safe mode (ticked) only removes files older than 24 hours. Files in use are
  skipped. Close Chrome / Edge / Firefox before cleaning browser cache.
  For full cleaning of C:\Windows\Temp, right-click the .exe and choose
  "Run as administrator".

STARTUP PROGRAMS (purple tab)
  Lists every program that starts by itself with Windows and suggests:
    KEEP         (green)  - security/antivirus, DSC token software, drivers,
                            backup/OneDrive, or programs you use every week
    YOUR CHOICE  (amber)  - used now and then, printer helpers, tax/e-filing
                            helpers, VPN tools
    CAN REMOVE   (red)    - updaters, browser auto-launch, and programs you
                            have not opened for over 30 days (or never)
  Each line shows when YOU last opened the program and how many times, as
  recorded by Windows.
  Click "Turn off..." on a line (or "Review suggested removals, one by one").
  You see the risk level first and must click Approve. Turning off does NOT
  uninstall anything; click "Turn on again..." to undo. Programs set for
  "All users" need admin rights: the app then opens Task Manager for you.

DAILY CHECK AT 11 AM (optional)
  Click "Set daily check at 11 AM" at the bottom of the health screen.
  The check then opens by itself every day at 11:00 AM (or soon after you
  switch on the PC). If you move the .exe later, click the button again.
  "Remove daily check" switches it off.

REPORTS
  Every check is saved as a text report. Click "View full report" for today's,
  or "Open past reports" for older ones. They are kept in:
    %LOCALAPPDATA%\PC Health and Cleaner\Health_Reports
  Only the last 7 days of reports are kept. Older reports are deleted
  automatically each time the app opens or a check runs.

QUESTIONS
  Developed by CA Rohit Ranade as the individual capstone project for the
  ICAI AICA Level-2 course.
