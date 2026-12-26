@echo off
setlocal
title LedgerLens - AI assisted ledger scrutiny
cd /d "%~dp0"

echo ============================================================
echo  LedgerLens - AI assisted ledger scrutiny
echo  Praveen P K, ACA - AICA Level 2 Capstone Project
echo ============================================================
echo.

set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY goto nopython

echo Checking the one dependency, pandas...
%PY% -c "import pandas" >nul 2>nul
if errorlevel 1 (
  echo Installing it now, this happens only the first time...
  %PY% -m pip install --quiet pandas openpyxl
)
%PY% -c "import pandas" >nul 2>nul
if errorlevel 1 goto nopandas

echo.
set PYTHONPATH=src
%PY% -m ledgerlens.cli
if errorlevel 1 goto failed

echo.
echo Rebuilding the single file dashboard...
%PY% tools\build_standalone.py
if errorlevel 1 goto failed

echo.
echo Opening the dashboard in your browser...
start "" "LedgerLens Dashboard.html"
echo.
echo Done. You can close this window.
echo.
pause
exit /b 0

:nopython
echo Python was not found on this computer.
echo.
echo Install it from https://www.python.org/downloads/
echo On the first screen of the installer, tick "Add python.exe to PATH".
echo Then run this file again.
echo.
pause
exit /b 1

:nopandas
echo The pandas library could not be installed.
echo.
echo Open a Command Prompt and run this, then try again:
echo     %PY% -m pip install pandas openpyxl
echo.
pause
exit /b 1

:failed
echo.
echo The run did not finish. The message above says why.
echo.
pause
exit /b 1
