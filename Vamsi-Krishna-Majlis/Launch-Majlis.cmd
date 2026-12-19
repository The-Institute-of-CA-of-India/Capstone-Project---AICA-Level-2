@echo off
setlocal
cd /d "%~dp0"
set "MAJLIS_NODE=%~dp0..\node\node.exe"
if exist "%MAJLIS_NODE%" goto ready
set "MAJLIS_NODE=node"
where node >nul 2>nul
if errorlevel 1 goto missing
:ready
if not exist .env goto configure
echo Keep this window open while using Majlis.
echo After the server starts, open http://localhost:3000 in Edge or Chrome.
echo To close Majlis, press Ctrl+C in this window.
"%MAJLIS_NODE%" --env-file=.env server.js
pause
exit /b
:configure
echo First run Setup-Majlis.cmd. See docs\WINDOWS-FIRST-USE.md.
pause
exit /b 1
:missing
echo Node.js was not found. See docs\WINDOWS-FIRST-USE.md for the portable ZIP setup.
pause
exit /b 1
