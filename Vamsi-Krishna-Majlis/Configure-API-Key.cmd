@echo off
setlocal
cd /d "%~dp0"
set "MAJLIS_NODE=%~dp0..\node\node.exe"
if exist "%MAJLIS_NODE%" goto ready
set "MAJLIS_NODE=node"
where node >nul 2>nul
if errorlevel 1 goto missing
:ready
"%MAJLIS_NODE%" scripts\configure-api-key.js
pause
exit /b
:missing
echo Node.js was not found. Follow docs\WINDOWS-FIRST-USE.md for the portable ZIP setup.
pause
exit /b 1
