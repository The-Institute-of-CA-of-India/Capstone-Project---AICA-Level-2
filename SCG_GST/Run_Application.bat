@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" gst_smart_recon.py
if errorlevel 1 (
  echo Application stopped with an error. Review the message above.
  pause
  exit /b 1
)
