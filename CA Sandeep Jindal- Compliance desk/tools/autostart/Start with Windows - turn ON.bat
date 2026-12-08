@echo off
rem Double-click to make Compliance Desk start (minimised) whenever you log in to Windows.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_autostart.ps1"
pause
