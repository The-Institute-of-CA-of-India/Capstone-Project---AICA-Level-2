@echo off
setlocal enabledelayedexpansion
title LedgerLens - scrutinise a ledger
cd /d "%~dp0"

echo ============================================================
echo  LedgerLens - scrutinise a ledger
echo ============================================================
echo.

set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY goto nopython

%PY% -c "import pandas" >nul 2>nul
if errorlevel 1 (
  echo Installing the one dependency, this happens only the first time...
  %PY% -m pip install --quiet pandas openpyxl
)

rem A ledger dragged onto this file is used directly. Otherwise ask for one.
set "LEDGER=%~1"
if not defined LEDGER (
  echo Choose the ledger file to scrutinise...
  for /f "delims=" %%I in ('powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Title = 'Choose the ledger or day book to scrutinise'; $d.Filter = 'Ledger files (*.csv;*.xlsx;*.xls)^|*.csv;*.xlsx;*.xls^|All files (*.*)^|*.*'; if ($d.ShowDialog() -eq 'OK') { $d.FileName }"') do set "LEDGER=%%I"
)
if not defined LEDGER goto cancelled
echo Ledger: !LEDGER!
echo.

set "TB="
set /p WANTTB="Do you also have a trial balance for the ratio analysis? (y/N): "
if /i "!WANTTB!"=="y" (
  for /f "delims=" %%I in ('powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Title = 'Choose the trial balance'; $d.Filter = 'Trial balance (*.csv;*.xlsx;*.xls)^|*.csv;*.xlsx;*.xls^|All files (*.*)^|*.*'; if ($d.ShowDialog() -eq 'OK') { $d.FileName }"') do set "TB=%%I"
)

echo.
set "CLIENT="
set /p CLIENT="Client name as it should appear on the report: "
if not defined CLIENT set "CLIENT=Client"

echo.
echo Running the scrutiny...
echo.
set PYTHONPATH=src
if defined TB (
  %PY% -m ledgerlens.cli --ledger "!LEDGER!" --trial-balance "!TB!" --client "!CLIENT!"
) else (
  %PY% -m ledgerlens.cli --ledger "!LEDGER!" --trial-balance "" --client "!CLIENT!"
)
if errorlevel 1 goto failed

echo.
%PY% tools\build_standalone.py
if errorlevel 1 goto failed

echo.
echo Opening the dashboard...
start "" "LedgerLens Dashboard.html"
echo.
echo The scrutiny report is in the output folder, as scrutiny_report.md
echo.
pause
exit /b 0

:cancelled
echo.
echo No file chosen, nothing was run.
echo.
pause
exit /b 0

:nopython
echo Python was not found on this computer.
echo.
echo Install it from https://www.python.org/downloads/
echo On the first screen of the installer, tick "Add python.exe to PATH".
echo.
pause
exit /b 1

:failed
echo.
echo The run did not finish. The message above says why.
echo.
echo The commonest cause is a column the loader could not recognise.
echo The file needs a date, an amount, a ledger name and a party name.
echo See docs\ARCHITECTURE.md for the headings it accepts.
echo.
pause
exit /b 1
