@echo off
rem Regenerates today's POS export for the showcase company (receipt numbers continue from last time).
cd /d "%~dp0"
set PY=%~dp0..\source\OmniBooks\.venv\Scripts\python.exe
if not exist "%PY%" (echo Python environment not found at %PY% - run source\OmniBooks\setup_windows.bat first. & pause & exit /b 1)
"%PY%" "%~dp0..\source\OmniBooks\tools\showcase\build_showcase.py" "%~dp0." --today
pause
