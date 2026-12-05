@echo off
cd /d "%~dp0"
.venv\Scripts\python manage.py go_live
pause
