@echo off
title GST Return Tracker - Launcher
cd /d "%~dp0"

rem ---- find Python (py launcher or python) ----
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"

if not defined PY (
  echo.
  echo  Python is not installed on this computer.
  echo  Installing Python 3.12 now - one time only, please wait a few minutes...
  echo.
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo.
    echo  Automatic installation did not work.
    echo  Please install Python from  https://www.python.org/downloads/
    echo  IMPORTANT: on the first screen tick  "Add python.exe to PATH"  and click Install Now.
    echo  Then double-click Run_GST_Tracker.bat again.
    start "" https://www.python.org/downloads/
    pause
    exit /b
  )
  echo.
  echo  Python is installed. Please CLOSE this window and double-click Run_GST_Tracker.bat again.
  pause
  exit /b
)

echo  Starting GST Return Tracker... (first start installs the needed libraries - a few minutes)
%PY% "GST_Return_Tracker.py"
if errorlevel 1 (
  echo.
  echo  The program stopped with an error - please send a photo of this window.
  pause
)
