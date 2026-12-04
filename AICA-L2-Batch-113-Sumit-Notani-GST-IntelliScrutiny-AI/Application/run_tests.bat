@echo off
title GST IntelliScrutiny AI - Automated tests
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
"%PY%" -m pytest ..\Tests -v
pause
