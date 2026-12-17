INTERNAL AUDIT AI AGENT V2.0 - WINDOWS EXE LAUNCHER EDITION
========================================================
1. Extract the complete ZIP into a normal writable folder.
2. Stop any older audit server (Ctrl+C in its command window).
3. Double-click INTERNAL_AUDIT_AI_AGENT.exe. This is a native 64-bit
   Windows launcher, not a renamed HTML or batch file. It starts app.py
   using your existing Python, then the app opens the HTML dashboard.
4. If the dashboard does not open, visit http://127.0.0.1:8765.
5. Keep the Python console open during the audit; Ctrl+C stops it.
6. Click Load ABC Ltd. demo to use the included synthetic records.

IMPORTANT: The launcher needs installed Python and the adjacent source
files. Do not move the EXE outside the extracted folder. No additional
packages are needed for core CSV audit and HTML/CSV exports. The normal
launcher may use .venv if present. Optional Office exports and machine
learning require the optional packages described in START_HERE.txt.
If the executable is blocked by Windows policy, do not bypass that
policy; use the inspectable START_AUDIT_AGENT.bat alternative or ask IT.
The launcher is unsigned. Its C source is in launcher_source/.

OPTIONAL: BUILD A SINGLE EXE WITH PYTHON INCLUDED
=================================================
On Windows, run BUILD_STANDALONE_EXE.bat. It requires internet access
for PyInstaller installation and an interpreter supported by PyInstaller.
It builds the dependency-free core in dist/INTERNAL_AUDIT_AI_AGENT_STANDALONE.exe.
This is a separate optional build, not a prebuilt binary in this ZIP.
It excludes optional Office libraries and ML. It keeps audit data in
local_data beside the executable, not in temporary extraction files.
Windows and Python 3.15/PyInstaller compatibility must be checked locally.
If the installed Python is unsupported, use a compatible interpreter
side by side; do not remove your existing Python. Example from CMD:
BUILD_STANDALONE_EXE.bat "C:\Path\To\python.exe"

TESTING: The unchanged Python audit application passed 23 regression
 tests in Linux. The launcher was compiled as a Windows x64 PE executable
 and its import table inspected. Neither Windows launcher execution nor
 the optional PyInstaller build was tested in this environment. No
 claim of a verified standalone Windows build is made.
