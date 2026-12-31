@echo off
setlocal
cd /d "%~dp0"
set "PORTAL_NODE=%~dp0runtime\node.exe"
if not exist "%PORTAL_NODE%" set "PORTAL_NODE=node"
"%PORTAL_NODE%" --version >nul 2>&1
if errorlevel 1 (
  echo The Windows runtime is missing. Keep the runtime folder with the app.
  pause
  exit /b 1
)
echo L = Live ICAI verification with administrator review
echo S = Sample mode
choice /C LS /M "Choose a mode"
if errorlevel 2 (
  "%PORTAL_NODE%" start.mjs --sample
) else (
  "%PORTAL_NODE%" start.mjs
)
if errorlevel 1 pause
