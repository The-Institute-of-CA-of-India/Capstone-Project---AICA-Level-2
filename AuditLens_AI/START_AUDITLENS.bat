@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -c "import pandas,numpy,sklearn,openpyxl,tkinter" >nul 2>&1
if not errorlevel 1 goto run
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:run
".venv\Scripts\python.exe" auditlens.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo AuditLens could not start. Install 64-bit Python 3.11 or 3.12 from python.org with Tcl/Tk and PATH enabled. Internet is needed for first dependency installation.
pause
exit /b 1
