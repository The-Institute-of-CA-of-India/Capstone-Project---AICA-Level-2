# PC Health Check and Temp Cleaner

**Author:** CA Rohit Ranade
**Course:** ICAI AICA Level-2, individual capstone project
**Version:** 2.0
**Platform:** Windows 10 / 11 (single portable `.exe`, nothing to install)

---

## 1. The problem

A CA office runs on a handful of Windows PCs. They are used all day for the income-tax and GST portals, Tally, DSC tokens, Excel and PDF work. Over time these PCs slow down, and when they do, nobody knows why:

- the C: drive fills up with temporary files and browser cache;
- the PC has not been restarted for weeks, or a restart is pending after updates;
- many programs start by themselves with Windows and eat memory;
- virus definitions are old, or Windows has not been updated for months.

Staff are not IT people. A paid IT visit for every slow PC is costly, and free "PC cleaner" tools from the internet are often adware, or delete things without asking. In the middle of a return-filing deadline, a slow or crashed PC costs real money.

## 2. The solution

A small, safe desktop tool that any staff member can run with a double-click. It **checks** the PC, explains what it found in plain language, and **recommends** actions. **Nothing is changed or deleted unless the user approves it**, one action at a time, after seeing the risk.

It has three tabs:

| Tab | What it does |
|---|---|
| **PC health check** (blue) | Runs by itself when the app opens (10 to 30 seconds, read-only). Gives a health score out of 100 (Healthy / Fair / Needs attention), cards for disk, memory, processor, last restart, temp files, antivirus and Windows Update, and colour-coded findings: DO THIS, WATCH, NOTE, OK. |
| **Clean temp files** (teal) | Two steps: **1. Scan** (counts files and size, deletes nothing), then **2. Delete** after a Yes/No confirmation. Safe mode only removes files older than 24 hours. Files in use are skipped. |
| **Startup programs** (purple) | Lists every program that starts with Windows and marks it KEEP, YOUR CHOICE or CAN REMOVE, using when the user last opened it and how many times (as recorded by Windows). Turning a program off is reversible and does not uninstall it. |

## 3. Key features

- **Approve-before-action design.** Every recommended action shows *what it will do*, *the risk* and a *risk level* (LOW / MEDIUM), with Approve / Skip / Stop buttons.
  - Clean temp files: LOW (only files older than 24 hours)
  - Empty the Recycle Bin: MEDIUM (files cannot be restored)
  - Restart the PC: MEDIUM (2-minute warning, can be cancelled)
  - Update virus definitions, quick virus scan: LOW
  - Open Task Manager / Storage settings / Windows Update / Windows Security: LOW (only opens the screen)
- **Safety rules built into the code.** Cleaning works only inside fixed temp locations; every path is re-checked before deletion; shortcuts and junctions are never followed out of a temp folder; locked files are skipped, never forced.
- **Optional daily check at 11 AM** through Windows Task Scheduler (one click to set, one click to remove). The daily run only checks and recommends.
- **Text report** of every check, kept for 7 days in `%LOCALAPPDATA%\PC Health and Cleaner\Health_Reports`, then deleted automatically.
- **Sensible for CA offices:** DSC token software, antivirus, backup and drivers are always marked KEEP; tax/e-filing helpers and VPN tools are YOUR CHOICE.
- **Works offline.** No internet, no account, no data leaves the PC. No AI service is called at run time.

## 4. How to run

**For users (no Python needed)**
1. Download `PC Health and Cleaner.exe` from this folder.
2. Copy it to your Desktop or Documents and double-click it.
3. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway** (the file is not code-signed).
4. For full cleaning of `C:\Windows\Temp`, right-click the .exe and choose **Run as administrator**.

Full user instructions: [`README - User Guide.txt`](README%20-%20User%20Guide.txt)

**From the source (developers)**
1. Install Python 3.13 from python.org.
2. Double-click `source\Start PC Health and Cleaner.bat` (or run `pythonw source\Temp_Cleaner.pyw`).
3. To rebuild the .exe, double-click `source\build_files\Build EXE.bat`. It installs PyInstaller if needed and puts the new .exe in the main folder.

Command-line options: `--health` (start on the health check, used by the daily task), `--startup` (open on the Startup programs tab).

## 5. Technology used

| Part | Used for |
|---|---|
| Python 3.13 | Whole application (about 2,100 lines, one file) |
| Tkinter / ttk | Desktop window, colour tabs, cards, tables, approval dialogs |
| ctypes (Windows API) | Memory status, uptime, Recycle Bin size and emptying, high-DPI display, taskbar icon |
| winreg | Startup programs (Run keys, StartupApproved switch) and UserAssist last-used data |
| PowerShell cmdlets | `Get-MpComputerStatus`, `Update-MpSignature`, `Start-MpScan` (Microsoft Defender), `Get-HotFix` (last Windows update) |
| Windows Task Scheduler (`schtasks`) | Optional daily 11 AM check |
| PyInstaller | Packs Python and the app into one portable `.exe` |
| AI-assisted development (Claude) | Designing, writing and testing the code from plain-English requirements |

## 6. How it connects to the AICA Level-2 learning

- **Day 3, Python:** Python 3.13, IDLE, pip and libraries; the app is a pure-Python, standard-library program.
- **Day 4, building applications with AI:** the first version (temp cleaner) was built in class on Day 4 and then extended with the health check, approvals, daily schedule and startup tab.
- **Day 4, GitHub:** the project is version-controlled and submitted through a fork and pull request.
- **Responsible AI and data confidentiality (all days):** the tool works fully offline, sends nothing anywhere, and was built and tested without any client data. Every action needs a human's approval.

## 7. Folder contents

```
CA-Rohit-Ranade-PC-Health-and-Cleaner/
├── README.md                        this file
├── PC Health and Cleaner.exe        ready-to-run Windows app
├── README - User Guide.txt          plain-language user guide
└── source/
    ├── Temp_Cleaner.pyw             application source code
    ├── app.ico                      application icon
    ├── Start PC Health and Cleaner.bat   run from source
    └── build_files/
        ├── Build EXE.bat            rebuilds the .exe
        └── version.txt              .exe version details
```

## 8. Limitations and next steps

- Windows only. Not code-signed, so Windows SmartScreen warns on first run.
- Startup programs set for "All users" need admin rights; the app then opens Task Manager instead.
- Planned: an office-wide summary (one sheet showing every PC's score), disk-health (SMART) check, and a check that DSC token drivers and the e-filing utilities are current.

## 9. Disclaimer

Provided as-is for learning and internal office use. Deleted temp files and an emptied Recycle Bin cannot be restored; the app always asks before doing either.

---
© CA Rohit Ranade, 2026
