@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto badfolder
set "PYTHONUTF8=1"
title INTERNAL AUDIT AI AGENT - 2.0 Capstone Edition
if not exist "app.py" goto badfolder
if not exist "specialist.py" goto badfolder
echo ================================================================
echo INTERNAL AUDIT AI AGENT - 2.0 Capstone Edition
echo Core CSV audit runs on Python alone; optional packages not required.
echo ================================================================
set "PY="
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys,sqlite3; assert sys.version_info >= (3,10)" >nul 2>&1
  if not errorlevel 1 set "PY=.venv\Scripts\python.exe"
)
if defined PY goto found
py -c "import sys,sqlite3; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PY=py"
if defined PY goto found
python -c "import sys,sqlite3; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if not defined PY goto no_python
:found
"%PY%" -c "import sys,struct; print('Python:',sys.version.split()[0], str(struct.calcsize('P')*8)+' bit'); print(sys.executable)"
if /i "%~1"=="--install-extras" goto extras
if /i "%~1"=="--retry-ml" goto extras
goto start
:extras
if /i "%PY%"==".venv\Scripts\python.exe" goto install
if exist ".venv" goto badenv
"%PY%" -m venv --system-site-packages .venv
if errorlevel 1 goto setup_failed
set "PY=.venv\Scripts\python.exe"
:install
echo Installing optional packages into the private .venv only. Internet required.
"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 "%PY%" -m ensurepip --upgrade
for %%P in (openpyxl python-docx reportlab xlsxwriter scikit-learn) do (
  echo Checking/installing %%P ...
  "%PY%" -m pip install --disable-pip-version-check --only-binary=:all: %%P
  if errorlevel 1 echo Optional package %%P could not be installed. Core audit remains available.
)
:start
echo Starting the local audit application. Keep this window open.
echo If optional imports or Office exports are unavailable, use CSV/HTML or
echo run START_AUDIT_AGENT.bat --install-extras in Command Prompt.
"%PY%" app.py
if errorlevel 1 goto failed
exit /b 0
:badfolder
echo Extract the whole ZIP; START_AUDIT_AGENT.bat must be alongside app.py.
goto failed
:no_python
echo No usable Python 3.10 or later was found. Run py --list or python --version.
goto failed
:badenv
echo An old incomplete .venv exists. Rename ONLY .venv to .venv_old then retry extras.
echo The client data folder is not involved. Core audit can still start without extras.
goto failed
:setup_failed
echo Optional environment setup failed. Run this launcher without arguments to use core audit.
:failed
echo Review the message above. No automatic deletion of client data is performed.
pause
exit /b 1
