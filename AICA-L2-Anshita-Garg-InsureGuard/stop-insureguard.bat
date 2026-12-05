@echo off
rem ===========================================================================
rem  InsureGuard - stop everything started by start-insureguard.bat
rem  Stops whatever is listening on the web app (3000), AI API (8000) and n8n
rem  (5678, plus its task runner on 5679) ports, and closes their windows.
rem ===========================================================================
setlocal EnableExtensions EnableDelayedExpansion
title Stopping InsureGuard
echo.
echo  Stopping InsureGuard...
for %%p in (3000 8000 5678 5679) do (
  set "FOUND="
  for /f "tokens=5" %%i in ('netstat -ano ^| findstr /r /c:":%%p .*LISTENING"') do (
    if not "%%i"=="0" (
      taskkill /PID %%i /T /F >nul 2>&1
      set "FOUND=1"
    )
  )
  if defined FOUND (echo    port %%p  stopped) else (echo    port %%p  was not running)
)
rem Close the launcher's windows (their titles start with "InsureGuard - ").
taskkill /FI "WINDOWTITLE eq InsureGuard - *" /T /F >nul 2>&1
echo.
echo  Done.
echo.
pause
endlocal
