@echo off
title ESIC ^& PF Desk - Tally bridge
cd /d "%~dp0"
echo.
where node >nul 2>nul
if errorlevel 1 (
  echo  [X] Node.js is not installed. Install the LTS version from https://nodejs.org then run this again.
  echo.
  pause
  goto :eof
)
if not exist "ESIC-PF-Desk.html" (
  echo  [X] ESIC-PF-Desk.html not found. Keep this file in the same folder as the desk.
  pause
  goto :eof
)
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:9100"
node tally-bridge.js --port 9100 --tally http://localhost:9000
echo.
pause
