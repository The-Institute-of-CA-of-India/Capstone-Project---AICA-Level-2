@echo off
cd /d "%~dp0"
python -m caoffice serve --open
if errorlevel 1 pause
