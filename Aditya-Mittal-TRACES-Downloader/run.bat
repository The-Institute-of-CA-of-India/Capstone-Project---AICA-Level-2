@echo off
REM Starts TRACES Downloader. It opens in your web browser at http://localhost:8501
REM The small minimised window "TRACES Downloader" is the app itself - closing it closes the app.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First-time setup has not been done yet - running setup_windows.bat ...
  call setup_windows.bat || exit /b 1
)
start "TRACES Downloader" /min ".venv\Scripts\python.exe" main.py %*
