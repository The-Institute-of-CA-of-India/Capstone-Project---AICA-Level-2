@echo off
setlocal
cd /d "%~dp0"
echo GST SMART RECON - setup
echo First-time installation may require internet to download Python packages.
where py >nul 2>&1
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -c "import tkinter,openpyxl,reportlab; print('Dependencies ready')"
if errorlevel 1 goto fail
echo Setup complete. Double-click Run_Application.bat.
pause
exit /b 0
:fail
echo Setup failed. Install Python 3.12 or newer with Tcl/Tk and pip, then retry.
pause
exit /b 1
