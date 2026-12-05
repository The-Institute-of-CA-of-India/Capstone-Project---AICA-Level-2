@echo off
cd /d "%~dp0"
.venv\Scripts\python manage.py backup_now
pause
