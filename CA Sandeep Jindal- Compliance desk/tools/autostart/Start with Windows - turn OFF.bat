@echo off
rem Double-click to stop Compliance Desk starting automatically. The program and data are not touched.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0remove_autostart.ps1"
pause
