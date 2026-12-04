@echo off
title GST IntelliScrutiny AI - Installer
cd /d "%~dp0"
echo ============================================================
echo   GST IntelliScrutiny AI - Installation
echo   AICA Level 2 - Batch 113 - Capstone Edition
echo ============================================================
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python was not found. Install Python 3.11, 3.12 or 3.13 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation. Then run this file again.
  pause
  exit /b 1
)
python --version
echo.
echo [1/3] Creating a private virtual environment (.venv) ...
python -m venv .venv
if errorlevel 1 goto :err
echo [2/3] Upgrading pip ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
echo [3/3] Installing required packages (this can take a few minutes) ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :err
echo.
echo Installation complete. Double-click run_app.bat to start the application.
pause
exit /b 0
:err
echo.
echo Installation failed. Check your internet connection and Python version, then try again.
echo See README.md - Troubleshooting.
pause
exit /b 1
