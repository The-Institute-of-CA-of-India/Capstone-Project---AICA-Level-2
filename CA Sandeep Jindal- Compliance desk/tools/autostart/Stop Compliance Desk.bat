@echo off
rem Double-click to stop Compliance Desk (it runs without a window of its own).
rem Everything already saved stays saved. To start it again, double-click Compliance Desk.exe.
tasklist /FI "IMAGENAME eq Compliance Desk.exe" | find /I "Compliance Desk.exe" >nul
if errorlevel 1 (
  echo Compliance Desk is not running.
) else (
  taskkill /F /IM "Compliance Desk.exe" >nul
  echo Compliance Desk has been stopped.
)
pause
