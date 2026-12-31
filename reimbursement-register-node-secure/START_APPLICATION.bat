@echo off
title Reimbursement Register
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo Node.js is not installed on this computer.
  echo Please install Node.js from https://nodejs.org and then double-click this file again.
  echo.
  pause
  exit /b 1
)

echo Starting Reimbursement Register...
start "Reimbursement Register Server" cmd /k "cd /d "%~dp0" && npm start"
timeout /t 3 /nobreak >nul
start "" http://localhost:3000
echo The application should now be open in your browser.
echo Keep the server window open while using the application.
pause
