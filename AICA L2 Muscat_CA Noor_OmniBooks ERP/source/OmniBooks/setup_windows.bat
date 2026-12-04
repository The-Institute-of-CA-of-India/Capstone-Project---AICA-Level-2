@echo off
REM ============================================================
REM  OmniBooks - one-time setup
REM  Creates a private Python environment (.venv) and installs
REM  the 4 libraries the program needs. Needs internet once.
REM ============================================================
cd /d "%~dp0"
title OmniBooks setup - by CA Noor (noor36399@gmail.com)
echo.
echo  OmniBooks setup  -  designed ^& developed by CA Noor (noor36399@gmail.com)
echo  -----------------
echo  [1/3] Looking for Python 3.10 or newer ...
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  echo.
  echo  Python 3.10+ was not found on this computer.
  echo  Install it from https://www.python.org/downloads/windows/
  echo  and tick "Add python.exe to PATH" on the first screen.
  echo  Then restart the computer and run this file again.
  echo.
  pause
  exit /b 1
)
for /f "delims=" %%v in ('%PY% --version') do echo        found %%v
echo  [2/3] Creating the program environment ...
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
if not exist .venv\Scripts\python.exe (echo  Could not create the environment. & pause & exit /b 1)
echo  [3/3] Downloading and installing libraries (1-2 minutes) ...
.venv\Scripts\python.exe -m pip install --upgrade pip --quiet --disable-pip-version-check
.venv\Scripts\python.exe -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 (
  echo.
  echo  Installing libraries failed - check the internet connection and run this file again.
  pause
  exit /b 1
)
echo.
echo  ============================================================
echo   Setup complete.
echo   - "Start DEMO.bat"        : try the program with sample data
echo   - "Start OmniBooks.bat" : the real books
echo  ============================================================
echo.
pause
