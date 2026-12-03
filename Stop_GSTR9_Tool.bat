@echo off
REM Stops the GSTR-9 Table 8A Reconciliation tool, which runs without a window.
REM Normally not needed: use "Close the tool" in the sidebar, or it stops by itself
REM 30 minutes after the last browser tab of the tool was closed.
taskkill /IM GSTR9_8A_Reconciliation.exe /F >nul 2>nul
if errorlevel 1 (
    echo The tool was not running.
) else (
    echo The tool has been stopped.
)
timeout /t 3 >nul
