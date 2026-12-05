@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer, then run this file again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" py -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install -r requirements.txt
if errorlevel 1 goto :failed
python -m playwright install chromium
if errorlevel 1 goto :failed
python download_tax_updates.py --from-date 2026-04-01 --to-date 2026-12-04 --output "IncomeTaxNotifications" --headed
if errorlevel 1 goto :failed
echo.
echo Download finished. Check the IncomeTaxNotifications folder and manifest.csv.
pause
exit /b 0

:failed
echo.
echo The downloader stopped. Check the message above and try again.
pause
exit /b 1
